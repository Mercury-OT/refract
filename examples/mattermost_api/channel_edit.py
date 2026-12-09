"""Run the externally approved own-post edit against a disposable private channel."""

import argparse
import hashlib
import json
from pathlib import Path
from collections import Counter
import re
import subprocess
import time

import yaml

from refracto.declaration.loader import load_scenario
from refracto.errors import ActionFailureReason
from refracto.recorder import InMemoryRecorder
from refracto.runner import Adapters, run_scenario

from .adapters import MattermostHttp, MattermostNormalizer, single_header, strict_json
from .channel_message import ROOT, UNKNOWN, native_steps, page_observations, safe_record, select_fields, sources
from .run import sha256, utc_now, write_json


APPROVED_SHA256 = "477bb7f0da0a3a86cebd7dba11a31ec124d0ef776a11393fb1a772fe188754ab"
SLOTS = ("channel_path", "channel_id", "member_id", "control_id")
STEPS = ("enter", "type_draft", "send", "reveal_tools", "open_menu", "open_editor",
         "replace_text", "save", "reopen")


def text_digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def bind_reviewed(reviewed_path, fixture, directory):
    data = reviewed_path.read_bytes()
    if hashlib.sha256(data).hexdigest() != APPROVED_SHA256:
        raise ValueError("input differs from the reviewed nine steps")
    reviewed = directory / "reviewed.yaml"
    reviewed.write_bytes(data)
    load_scenario(reviewed)
    declaration = yaml.safe_load(data)
    for key in SLOTS:
        declaration["parameters"][key] = fixture[key]
    bound = directory / "bound.yaml"
    bound.write_text(yaml.safe_dump(declaration, allow_unicode=True, sort_keys=False), encoding="utf-8")
    load_scenario(bound)
    return bound, declaration["parameters"]


def check_fixture(fixture):
    if not re.fullmatch(r"/[a-z0-9_-]+/channels/[a-z0-9_-]+", fixture.get("channel_path", "")):
        raise ValueError("expected a private channel page route")
    for name in ("channel_id", "member_id", "control_id", "control_author_id"):
        if not re.fullmatch(r"[a-z0-9]{26}", fixture.get(name, "")):
            raise ValueError("missing independent channel, member or control identity")
    if fixture["control_author_id"] == fixture["member_id"]:
        raise ValueError("a different member must own the control")


def check_preflight(fixture, preflight, params):
    if any(preflight.get(k) != fixture[k] for k in (*SLOTS, "control_author_id")):
        raise ValueError("independently verified bindings do not match the fixture")
    roles = {"system": "system_user", "team": "team_user", "channel": "channel_user"}
    if any(preflight.get(k) != roles for k in ("member_roles", "peer_roles")):
        raise ValueError("both principals must have ordinary roles")
    if (preflight.get("checked_server_version") != fixture["server_version"]
            or preflight.get("actual_text") != params["revised"]
            or preflight.get("control_is_existing_other_author") is not True
            or preflight.get("observed_through_actor_credentials") is not True
            or preflight.get("owns_no_posts") is not True
            or type(preflight.get("own_ui_post_count")) is not int or preflight["own_ui_post_count"] != 0):
        raise ValueError("control observation or initial member state is unverified")


def export_observations(events):
    observations = page_observations(events)
    for name, event in events.items():
        row = observations[name]
        rendered = row["rendered"]
        actual = event.get("rendered", {})
        if "selection" in event:
            row["selection"] = select_fields(event["selection"], ("object_id", "object_matches", "control_matches"))
        for view, original in zip(rendered.get("channel.view", []),
                                  actual.get("channel.view", {}).get("identified", [])
                                  + actual.get("channel.view", {}).get("anonymous", []), strict=True):
            view.update(select_fields(original["fields"], ("own_post_count",)))
        for anchor in ("channel.post_tools", "channel.post_editor", "channel.edit_menu_item"):
            if anchor not in actual:
                continue
            items = rendered[anchor] = []
            for kind in ("identified", "anonymous"):
                for obj in actual[anchor].get(kind, []):
                    item = {"kind": kind, **select_fields(obj, ("id",))}
                    item.update(select_fields(obj["fields"], ("post_id",)))
                    if anchor == "channel.post_editor" and isinstance(obj["fields"].get("value"), str):
                        item["value_sha256"] = text_digest(obj["fields"]["value"])
                    items.append(item)
    return observations


def _fresh(event):
    return (event.get("new_document") is True and bool(event.get("frame_id"))
            and bool(event.get("document_before")) and bool(event.get("document_after"))
            and event["document_before"] != event["document_after"])


def _all_observed(*comparisons):
    """One observed contradiction is conclusive; agreement needs every observation."""
    if False in comparisons:
        return False
    return None if None in comparisons else True


def _matches(observed, expected):
    if not isinstance(observed, dict):
        return None
    return _all_observed(*(observed[k] == v if k in observed else None for k, v in expected.items()))


def _one_post(rows, identity, digest):
    if not isinstance(rows, list) or not identity:
        return None
    matches = []
    complete = True
    for row in rows:
        if row.get("kind") != "identified" or not row.get("id") or row["id"] != row.get("post_id"):
            complete = False
        elif row["id"] == identity:
            matches.append(row)
    if len(matches) > 1:
        return False
    if not matches:
        return False if complete else None
    return _all_observed(complete or None, _matches(matches[0], {"message_sha256": digest}))


def _selection(event, identity):
    observed = event.get("selection", {})
    if not identity or not observed.get("object_id") or not all(
            type(observed.get(k)) is int and observed[k] == 1 for k in ("object_matches", "control_matches")):
        return None
    return observed["object_id"] == identity


def _primary(records, name):
    found = [r for r in records if r.get("step") == name]
    if len(found) != 1:
        return None
    record = found[0]
    if (not record.get("request_id") or record.get("user") != "member"
            or type(record.get("session_generation")) is not int):
        return None
    return record


def _write(record, params, new_id, *, saving):
    if not record or (saving and not new_id):
        return None
    method, path, status, text = (("PUT", f"/api/v4/posts/{new_id}/patch", 200, params["revised"])
                                  if saving else ("POST", "/api/v4/posts", 201, params["draft"]))
    request = {"message": text}
    if not saving:
        request["channel_id"] = params["channel_id"]
    response = {"message": text, "channel_id": params["channel_id"], "user_id": params["member_id"]}
    if saving:
        response["id"] = new_id
    observed_id = (record.get("response") or {}).get("id")
    # Missing ID in this bounded export gives no identity evidence. A known,
    # non-empty peer ID or an explicitly empty ID contradicts the obligation.
    identity = (isinstance(observed_id, str) and bool(observed_id) and observed_id != params["control_id"]
                if observed_id is not None else None)
    return _all_observed(_matches(record, {"method": method, "actual_path": path, "status": status}),
                         _matches(record.get("request"), request),
                         _matches(record.get("response"), response), identity)


def _visible(rendered, anchor):
    objects = rendered.get(anchor)
    return bool(objects) if isinstance(objects, list) else None


def evidence_agrees(name, observations, records, params):
    """None denotes unavailable evidence; False requires an observed mismatch."""
    event = observations.get(name, {})
    entry = observations.get("enter", {})
    if (event.get("timeline_complete") is not True or not event.get("action_id")
            or not entry.get("context_id") or event.get("context_id") != entry["context_id"]):
        return None
    rendered = event.get("rendered", {})
    sent = _primary(records, "send")
    creation = _write(sent, params, None, saving=False)
    if name == "send":
        return creation
    new_id = sent["response"]["id"] if creation is True else None
    revised = text_digest(params["revised"])
    if name in ("enter", "reopen"):
        if not _fresh(event):
            return None
        if name == "reopen" and (event["frame_id"] != entry.get("frame_id")
                                 or event["document_before"] != entry.get("document_after")):
            return None
        views = rendered.get("channel.view")
        view = views[0] if isinstance(views, list) and len(views) == 1 else None
        channel = _matches(view, {"path": params["channel_path"]})
        rows = rendered.get("channel.posts")
        control = _one_post(rows, params["control_id"], revised)
        if name == "enter":
            own_count = (view or {}).get("own_post_count")
            return _all_observed(channel, control, _visible(rendered, "channel.composer"),
                                 own_count == 0 if type(own_count) is int else None)
        return _all_observed(channel, control, _one_post(rows, new_id, revised))
    if name == "type_draft":
        return True
    if not new_id:
        return None
    if name == "save":
        record = _primary(records, name)
        if record and (record["request_id"] == sent["request_id"]
                       or record["session_generation"] != sent["session_generation"]):
            record = None
        return _all_observed(_selection(event, new_id), _write(record, params, new_id, saving=True))
    if name == "reveal_tools":
        tools = rendered.get("channel.post_tools")
        if not isinstance(tools, list):
            return None
        identified = [r for r in tools if r.get("kind") == "identified"
                      and r.get("id") and r["id"] == r.get("post_id")]
        matches = sum(r["id"] == new_id for r in identified)
        if matches > 1 or len(identified) == len(tools):
            return matches == 1
        return None
    if name == "open_menu":
        return _all_observed(_selection(event, new_id), _visible(rendered, "channel.edit_menu_item"))
    if name in ("open_editor", "replace_text"):
        editors = rendered.get("channel.post_editor")
        if not isinstance(editors, list):
            return None
        identified = [r for r in editors if r.get("kind") == "identified" and r.get("id")]
        matches = [r for r in identified if r["id"] == new_id]
        if len(matches) > 1 or not matches and len(identified) == len(editors):
            return False
        if not matches:
            return None
        expected = params["draft"] if name == "open_editor" else params["revised"]
        return _all_observed(len(identified) == len(editors) or None,
                             _matches(matches[0], {"value_sha256": text_digest(expected)}))
    raise ValueError("unknown reviewed step")


def classify(steps, observations, records, params):
    result = dict.fromkeys(STEPS, UNKNOWN)
    for name in STEPS:
        native = steps.get(name, {}).get("status")
        expected = "COMPLETED" if name == "type_draft" else "PASSED"
        if native not in (expected, "FAILED"):
            continue
        agrees = evidence_agrees(name, observations, records, params)
        if agrees is False:
            result[name] = "FAIL"
        elif agrees is True and native == expected:
            result[name] = "COMPLETED" if name == "type_draft" else "PASS"
    return result


def checks_complete(bound, steps):
    for declared in load_scenario(bound).steps:
        expected = [("frontend", a.check) for a in declared.expect.frontend]
        expected.extend(("response", a.check) for a in declared.expect.response)
        if declared.request_asserted:
            expected.append(("request", "request"))
        actual = steps.get(declared.id, {}).get("checks", [])
        if not all(c["ok"] is True for c in actual) or Counter(expected) != Counter(
                (c["point"], c["check"]) for c in actual):
            return False
    return True


def run(reviewed_path, fixture_path, directory):
    start, started = time.monotonic(), utc_now()
    directory.mkdir(mode=0o700, parents=True, exist_ok=False)
    fixture_bytes = fixture_path.read_bytes()
    fixture = strict_json(fixture_bytes.decode("utf-8"))
    check_fixture(fixture)
    bound, params = bind_reviewed(reviewed_path, fixture, directory)
    preflight_path = fixture_path.with_name("preflight.json")
    preflight_bytes = preflight_path.read_bytes()
    check_preflight(fixture, strict_json(preflight_bytes.decode("utf-8")), params)
    frozen = {"reviewed": APPROVED_SHA256, "bound": sha256(bound),
              "fixture": hashlib.sha256(fixture_bytes).hexdigest(),
              "preflight": hashlib.sha256(preflight_bytes).hexdigest(), "sources": sources(),
              "revision": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
              "projections": ["e2e"], "started_at": started}
    write_json(directory / "freeze.json", frozen)
    result = {"status": UNKNOWN, "strict_pass": False, "native_status": None,
              "obligations": dict.fromkeys(STEPS, UNKNOWN)}
    try:
        from .channel_edit_page import ChannelEditUi
        from .channel_page import ChannelPageAuth

        ping = MattermostHttp(fixture["base_url"]).exchange("GET", "/api/v4/system/ping")
        version = single_header(ping.headers, "X-Version-Id")
        if (ping.status != 200 or not (version == "11.11.4" or version.startswith("11.11.4."))
                or fixture["server_version"] not in (version, "11.11.4")):
            raise ValueError("fixture release mismatch")
        ui = ChannelEditUi(fixture["base_url"], fixture["channel_path"])
        auth = ChannelPageAuth(fixture["member_id"], fixture["storage_state"], logical_user="member")
        adapters = Adapters(auth, None, None, ui, InMemoryRecorder, None, MattermostNormalizer())
        report = run_scenario(bound, adapters, projections=("e2e",))
        domain, = report.domains
        steps = native_steps(domain)
        for step in steps.values():
            detail = step["reason"] or ""
            step["reason"] = next((r.value for r in ActionFailureReason if r.value in detail), None)
        result.update(native_status=report.status, domain_status=domain.status, steps=steps, server_version=version)
        observations = export_observations(ui.observations)
        records = [safe_record(r) for r in domain.provider_recordings]
        result.update(observations=observations, recordings=records)
        facts = classify(steps, observations, records, params)
        passed = (report.passed and tuple(steps) == STEPS and checks_complete(bound, steps)
                  and [r["step"] for r in records] == ["send", "save"]
                  and all(facts[k] == ("COMPLETED" if k == "type_draft" else "PASS") for k in STEPS))
        result.update(obligations=facts, strict_pass=passed,
                      status="PASS" if passed else "FAIL" if "FAIL" in facts.values() else UNKNOWN)
    except Exception as exc:
        result["runner_error_type"] = type(exc).__name__
    integrity = (sha256(directory / "reviewed.yaml") == sha256(reviewed_path) == APPROVED_SHA256
                 and sha256(bound) == frozen["bound"] and sha256(fixture_path) == frozen["fixture"]
                 and sha256(preflight_path) == frozen["preflight"] and sources() == frozen["sources"])
    if not integrity:
        result.update(status=UNKNOWN, strict_pass=False, obligations=dict.fromkeys(STEPS, UNKNOWN))
    result.update(integrity=integrity, ended_at=utc_now(), elapsed_seconds=time.monotonic() - start)
    payload = json.dumps(result, ensure_ascii=False, allow_nan=False)
    if any(c.get("value") and c["value"] in payload for c in fixture["storage_state"]["cookies"]
           if c["name"] in ("MMAUTHTOKEN", "MMCSRF")):
        result = {"status": UNKNOWN, "strict_pass": False, "export_error": "credential_reflection"}
    write_json(directory / "result.json", result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("scenario", "fixture", "output-dir"):
        parser.add_argument("--" + name, required=True, type=Path)
    args = parser.parse_args()
    result = run(args.scenario, args.fixture, args.output_dir)
    print(json.dumps(select_fields(result, ("status", "native_status", "obligations", "runner_error_type"))))
    return 0 if result["strict_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
