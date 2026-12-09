"""Offline evidence controls for the nine-step edit and reopen pilot."""

from pathlib import Path

import pytest

from examples.mattermost_api.channel_edit import (
    STEPS, UNKNOWN, bind_reviewed, check_fixture, classify, export_observations, sources, text_digest,
)


@pytest.fixture
def run_evidence():
    params = {"channel_id": "channel", "channel_path": "/one/channels/private", "member_id": "member",
              "control_id": "peer-post", "draft": "Draft", "revised": "Final"}
    def row(identity, text):
        return {"kind": "identified", "id": identity, "post_id": identity, "message_sha256": text_digest(text)}
    events = {name: {"action_id": name, "context_id": "browser", "timeline_complete": True,
                     "rendered": {}} for name in STEPS}
    for name, before, after in (("enter", "blank", "first"), ("reopen", "first", "second")):
        event = events[name]
        event.update(frame_id="frame", new_document=True, document_before=before, document_after=after)
        event["rendered"].update({"channel.view": [{"path": params["channel_path"], "own_post_count": 0}],
                                  "channel.posts": [row("peer-post", "Final")], "channel.composer": [{}]})
    events["reopen"]["rendered"]["channel.posts"].append(row("mine", "Final"))
    events["reveal_tools"]["rendered"]["channel.post_tools"] = [{"kind": "identified", "id": "mine", "post_id": "mine"}]
    events["open_menu"]["rendered"]["channel.edit_menu_item"] = [{"kind": "anonymous"}]
    for name in ("open_menu", "save"):
        events[name]["selection"] = {"object_id": "mine", "object_matches": 1, "control_matches": 1}
    for name, text in (("open_editor", "Draft"), ("replace_text", "Final")):
        events[name]["rendered"]["channel.post_editor"] = [
            {"kind": "identified", "id": "mine", "value_sha256": text_digest(text)}]
    records = []
    for name, method, path, status, text in (("send", "POST", "/api/v4/posts", 201, "Draft"),
                                            ("save", "PUT", "/api/v4/posts/mine/patch", 200, "Final")):
        records.append({"step": name, "method": method, "actual_path": path, "status": status, "user": "member",
                        "session_generation": 0, "request_id": "request-" + name,
                        "request": {"message": text, "channel_id": "channel"},
                        "response": {"id": "mine", "message": text, "channel_id": "channel", "user_id": "member"}})
    steps = {name: {"status": "COMPLETED" if name == "type_draft" else "PASSED"} for name in STEPS}
    return steps, events, records, params


def test_all_nine_steps_preserve_assertion_free_action(run_evidence):
    assert classify(*run_evidence) == {
        name: "COMPLETED" if name == "type_draft" else "PASS" for name in STEPS}


@pytest.mark.parametrize(("defect", "step", "native", "expected"), [
    ("stale", "reopen", "FAILED", "FAIL"), ("peer-only", "reopen", "FAILED", "FAIL"),
    ("duplicate", "reopen", "FAILED", "FAIL"), ("peer-changed", "reopen", "FAILED", "FAIL"),
    ("anonymous", "reopen", "FAILED", UNKNOWN), ("partial", "reopen", "PASSED", UNKNOWN),
    ("old-document", "reopen", "PASSED", UNKNOWN), ("other-context", "reopen", "PASSED", UNKNOWN),
    ("absent-save", "save", "ERROR", UNKNOWN), ("save-path", "save", "FAILED", "FAIL"),
    ("wrong-returned-id", "save", "FAILED", "FAIL"), ("replayed", "save", "PASSED", UNKNOWN),
    ("wrong-selection", "save", "PASSED", "FAIL"), ("invalid-selection-count", "open_menu", "PASSED", UNKNOWN),
    ("bad-editor", "replace_text", "FAILED", "FAIL"), ("no-editor-evidence", "open_editor", "PASSED", UNKNOWN),
    ("wrong-tools", "reveal_tools", "FAILED", "FAIL"),
])
def test_identity_and_availability_controls(run_evidence, defect, step, native, expected):
    steps, events, records, params = run_evidence
    event = events[step]
    steps[step]["status"] = native
    rows = events["reopen"]["rendered"]["channel.posts"]
    if defect == "stale":
        rows[1]["message_sha256"] = text_digest(params["draft"])
    elif defect == "peer-only":
        rows.pop()
    elif defect == "duplicate":
        rows.append(rows[1].copy())
    elif defect == "peer-changed":
        rows[0]["message_sha256"] = text_digest("changed")
    elif defect == "anonymous":
        rows.append({"kind": "anonymous"})
    elif defect == "partial":
        event["timeline_complete"] = False
    elif defect == "old-document":
        event["document_after"] = event["document_before"]
    elif defect == "other-context":
        event["context_id"] = "other"
    elif defect == "absent-save":
        records.pop()
    elif defect == "save-path":
        records[1]["actual_path"] = "/api/v4/posts/peer-post/patch"
    elif defect == "wrong-returned-id":
        records[1]["response"]["id"] = "peer-post"
    elif defect == "replayed":
        records[1]["request_id"] = records[0]["request_id"]
    elif defect == "wrong-selection":
        event["selection"]["object_id"] = "peer-post"
    elif defect == "invalid-selection-count":
        event["selection"]["control_matches"] = True
    elif defect == "bad-editor":
        event["rendered"]["channel.post_editor"][0]["id"] = "peer-post"
    elif defect == "no-editor-evidence":
        event["rendered"].clear()
    elif defect == "wrong-tools":
        event["rendered"]["channel.post_tools"][0].update(id="peer-post", post_id="peer-post")
    assert classify(*run_evidence)[step] == expected


@pytest.mark.parametrize("native", ["PASSED", "FAILED", "ERROR", "BLOCKED"])
@pytest.mark.parametrize("defect,step,contradiction", [
    ("missing-identity", "save", False), ("missing-receipt", "save", False),
    ("wrong-id-receipt", "save", True), ("wrong-route", "save", True),
    ("missing-count", "enter", False), ("false-count", "enter", False),
    ("missing-path", "enter", False), ("unknown-original", "open_editor", False),
    ("missing-editor-id", "replace_text", False), ("missing-tool-id", "reveal_tools", False),
    ("incomplete-unrelated-row", "reopen", False), ("stale-and-unrelated-unknown", "reopen", True),
    ("fresh-but-absent", "reopen", True), ("known-duplicate", "reopen", True),
    ("unavailable-final-value", "reopen", False),
])
def test_complete_contradiction_and_missing_evidence_under_native_status(
        run_evidence, native, defect, step, contradiction):
    steps, events, records, params = run_evidence
    steps[step]["status"] = native
    page = events[step]["rendered"]
    if defect == "missing-identity":
        del records[1]["response"]["id"]
    elif defect == "missing-receipt":
        del events[step]["selection"]
    elif defect == "wrong-id-receipt":
        events[step]["selection"]["object_id"] = "peer-post"
    elif defect == "wrong-route":
        records[1]["actual_path"] = "/api/v4/posts/peer-post/patch"
    elif defect == "missing-count":
        del page["channel.view"][0]["own_post_count"]
    elif defect == "false-count":
        page["channel.view"][0]["own_post_count"] = False
    elif defect == "missing-path":
        del page["channel.view"][0]["path"]
    elif defect == "unknown-original":
        del records[0]["response"]["id"]
    elif defect == "missing-editor-id":
        del page["channel.post_editor"][0]["id"]
    elif defect == "missing-tool-id":
        del page["channel.post_tools"][0]["id"]
    elif defect == "incomplete-unrelated-row":
        page["channel.posts"].append({"kind": "anonymous"})
    elif defect == "stale-and-unrelated-unknown":
        page["channel.posts"][1]["message_sha256"] = text_digest(params["draft"])
        page["channel.posts"].append({"kind": "anonymous"})
    elif defect == "fresh-but-absent":
        page["channel.posts"].pop()
    elif defect == "known-duplicate":
        page["channel.posts"].append(page["channel.posts"][1].copy())
    elif defect == "unavailable-final-value":
        del page["channel.posts"][1]["message_sha256"]
    result = classify(*run_evidence)
    assert result[step] == ("FAIL" if contradiction and native in ("PASSED", "FAILED") else UNKNOWN)
    assert steps[step]["status"] == native


def test_native_failure_alone_cannot_confirm_business_failure(run_evidence):
    steps, events, records, params = run_evidence
    for step in STEPS:
        steps[step]["status"] = "FAILED"
    assert classify(steps, events, records, params) == dict.fromkeys(STEPS, UNKNOWN)


def test_only_expected_local_page_evidence_is_exported():
    raw = {"replace_text": {"rendered": {
        "channel.post_editor": {"identified": [{"id": "mine", "fields": {
            "value": "private text", "secret": "private metadata"}}]},
        "channel.view": {"anonymous": [{"fields": {"path": "/page", "own_post_count": 1}}]},
        "channel.edit_menu_item": {"anonymous": [{"fields": {"private": "data"}}]}}}}
    rendered = export_observations(raw)["replace_text"]["rendered"]
    assert rendered["channel.post_editor"] == [
        {"kind": "identified", "id": "mine", "value_sha256": text_digest("private text")}]
    assert rendered["channel.view"][0]["own_post_count"] == 1
    assert "private" not in repr(rendered)


def test_cannot_run_a_substitute_input(tmp_path):
    incoming = tmp_path / "substitute.yaml"
    incoming.write_text("schema_version: 1\n")
    with pytest.raises(ValueError, match="reviewed nine steps"):
        bind_reviewed(incoming, {}, tmp_path)
    assert not (tmp_path / "bound.yaml").exists()


def test_requires_an_independent_control_author():
    fixture = {"channel_path": "/one/channels/two", "channel_id": "c" * 26, "control_id": "p" * 26,
               "member_id": "a" * 26, "control_author_id": "a" * 26}
    with pytest.raises(ValueError, match="different member"):
        check_fixture(fixture)


def test_freeze_includes_edit_sources_and_browser_core():
    inventory = sources()
    assert all(str(path) in inventory for path in (
        Path("examples/mattermost_api/channel_edit.py"), Path("examples/mattermost_api/channel_edit_page.py"),
        Path("refracto_browser/_object_target.py"), Path("refracto/runner.py")))


@pytest.mark.parametrize("defect", ["bindings", "role", "peer-read", "count", "text"])
def test_preflight_disagreements_are_rejected(defect):
    from examples.mattermost_api.channel_edit import check_preflight

    fixture = {"channel_id": "channel", "channel_path": "/team/channels/demo", "member_id": "author",
               "control_id": "control", "control_author_id": "peer", "server_version": "11.11.4"}
    roles = {"system": "system_user", "team": "team_user", "channel": "channel_user"}
    preflight = {**fixture, "member_roles": roles, "peer_roles": roles, "checked_server_version": "11.11.4",
                 "actual_text": "final", "control_is_existing_other_author": True,
                 "observed_through_actor_credentials": True, "owns_no_posts": True, "own_ui_post_count": 0}
    params = {"revised": "final"}
    check_preflight(fixture, preflight, params)
    changes = {"bindings": {"control_id": "some-other-post"}, "role": {"peer_roles": {}},
               "peer-read": {"observed_through_actor_credentials": False}, "count": {"own_ui_post_count": False},
               "text": {"actual_text": "unconfirmed"}}
    with pytest.raises(ValueError):
        check_preflight(fixture, {**preflight, **changes[defect]}, params)


def test_duplicate_observed_check_cannot_replace_a_required_check():
    from examples.mattermost_api.channel_edit import checks_complete
    from examples.mattermost_api.channel_message import CANONICAL, load_scenario

    steps = {}
    for step in load_scenario(CANONICAL).steps:
        pairs = [("frontend", a.check) for a in step.expect.frontend]
        pairs.extend(("response", a.check) for a in step.expect.response)
        if step.request_asserted:
            pairs.append(("request", "request"))
        steps[step.id] = {"checks": [{"point": p, "check": c, "ok": True} for p, c in pairs]}
    assert checks_complete(CANONICAL, steps)
    checks = steps["reopen_channel"]["checks"]
    checks[-1] = checks[0].copy()
    assert not checks_complete(CANONICAL, steps)
