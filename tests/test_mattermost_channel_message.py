"""Offline controls for the reviewed page declaration; none sends a target request."""

import copy
import json

import pytest
import yaml

from examples.mattermost_api.channel_message import (
    CANONICAL, SAME_TEXT, UNKNOWN, bind_declaration, classify, load_scenario, page_observations, run, same_text_control,
)
from refracto.declaration.run_values import bind_run_values
from refracto.projection.frontend import _eval_frontend


BINDINGS = {"channel_path": "/team/channels/private", "channel_id": "channel", "member_id": "member"}


def test_binding_changes_only_the_three_environment_slots(tmp_path):
    bound = bind_declaration(CANONICAL, BINDINGS, tmp_path)
    expected = yaml.safe_load(CANONICAL.read_bytes())
    expected["parameters"].update(BINDINGS)
    assert yaml.safe_load(bound.read_bytes()) == expected
    assert (tmp_path / "reviewed.yaml").read_bytes() == CANONICAL.read_bytes()


def test_changed_status_cannot_be_bound_as_the_approved_scenario(tmp_path):
    altered = tmp_path / "changed.yaml"
    altered.write_text(CANONICAL.read_text().replace("value: 201", "value: 200"))
    with pytest.raises(ValueError, match="approved four steps"):
        bind_declaration(altered, BINDINGS, tmp_path)
    assert not (tmp_path / "bound.yaml").exists()


@pytest.mark.parametrize(("case", "native", "business"), [
    ("baseline", "PASSED", "PASS"),
    ("same-text-different-id", "FAILED", "FAIL"),
    ("duplicate-id", "FAILED", "FAIL"),
    ("wrong-text", "FAILED", "FAIL"),
    ("anonymous", "FAILED", UNKNOWN),
    ("incomplete", "PASSED", UNKNOWN),
    ("old-document", "PASSED", UNKNOWN),
    ("reused-loader-id", "PASSED", UNKNOWN),
    ("different-context", "PASSED", UNKNOWN),
])
def test_reread_requires_identified_complete_fresh_page(tmp_path, case, native, business):
    bound, _ = bind_run_values(load_scenario(bind_declaration(CANONICAL, BINDINGS, tmp_path)))
    reread = bound.steps[-1]
    expected_text = next(item.value for item in bound.inputs if item.kind == "message")
    returned_id = "new-post"
    observed_id = "older-post" if case == "same-text-different-id" else returned_id
    text = "different" if case == "wrong-text" else expected_text
    item = {"id": observed_id, "fields": {"post_id": observed_id, "message": text}}
    posts = {"identified": [item], "anonymous": []}
    if case == "duplicate-id":
        posts["identified"].append(copy.deepcopy(item))
    if case == "anonymous":
        posts["anonymous"].append({"fields": {"message": "unrelated private text"}})
    rendered = {"channel.view": {"anonymous": [{"fields": {"path": BINDINGS["channel_path"]}}]},
                "channel.posts": posts}
    source, = reread.bind
    assert (source.from_step, source.field) == ("send", "id")
    bindings = {source.placeholder: returned_id}
    checks = [_eval_frontend(check, rendered, bindings, bound.inputs) for check in reread.expect.frontend]
    status = "PASSED" if all(check.ok for check in checks) else "FAILED"
    assert status == native
    observations = page_observations({"enter_channel": {
        "context_id": "ctx", "frame_id": "frame", "document_after": "initial",
    }, "reopen_channel": {
        "rendered": rendered, "new_document": case != "old-document", "timeline_complete": case != "incomplete",
        "context_id": "other" if case == "different-context" else "ctx", "frame_id": "frame",
        "document_before": "initial", "document_after": "initial" if case == "reused-loader-id" else "fresh",
    }})
    assert "unrelated private text" not in repr(observations)
    steps = {"send": {"status": "PASSED"}, "reopen_channel": {"status": status}}
    records = [{"step": "send", "method": "POST", "actual_path": "/api/v4/posts",
                "response": {"id": returned_id, "message": expected_text}}]
    assert classify(steps, observations, records, bound)["reopen_channel"] == business


def test_unattributed_post_is_not_a_send_pass():
    steps = {"send": {"status": "ERROR"}}
    observations = {"send": {"associated_count": 0}}
    assert classify(steps, observations, [], load_scenario(CANONICAL))["send"] == UNKNOWN


def test_fixed_text_template_changes_only_message_data(tmp_path):
    bound = bind_declaration(SAME_TEXT, BINDINGS, tmp_path)
    original = yaml.safe_load(CANONICAL.read_bytes())
    del original["parameters"]["run_token"]
    original["parameters"]["message"] = "Friday delivery"
    assert yaml.safe_load(SAME_TEXT.read_bytes()) == original
    original["parameters"].update(BINDINGS)
    assert yaml.safe_load(bound.read_bytes()) == original


@pytest.mark.parametrize("case", [
    "baseline", "old-missing-on-entry", "new-present-on-entry", "old-gone", "wrong-old-text",
    "wrong-new-text", "duplicated-new", "unidentified-on-entry", "missing-snapshot",
])
def test_same_text_control_requires_both_identified_rows_across_documents(case):
    import hashlib

    digest = hashlib.sha256(b"Friday delivery").hexdigest()
    old = {"kind": "identified", "id": "old", "post_id": "old", "message_sha256": digest}
    new = {**old, "id": "new", "post_id": "new"}
    before, after = [old], [old.copy(), new]
    if case == "old-missing-on-entry":
        before.clear()
    if case == "new-present-on-entry":
        before.append(new)
    if case == "old-gone":
        del after[0]
    if case == "wrong-old-text":
        after[0]["message_sha256"] = "different"
    if case == "wrong-new-text":
        new["message_sha256"] = "different"
    if case == "duplicated-new":
        after.append(new)
    if case == "unidentified-on-entry":
        before.append({"kind": "anonymous"})
    observations = {}
    for step, rows in (("enter_channel", before), ("reopen_channel", after)):
        observations[step] = {"new_document": True, "timeline_complete": True,
                              "rendered": {"channel.posts": rows}}
    if case == "missing-snapshot":
        del observations["enter_channel"]
    records = [{"step": "send", "response": {"id": "new"}}]
    control = same_text_control(observations, records, "old", load_scenario(SAME_TEXT))
    assert control["verified"] is (case == "baseline")


@pytest.mark.parametrize("old_id", [None, True, [], "short"])
def test_fixed_text_control_requires_independent_seed_binding(tmp_path, old_id):
    fixture = tmp_path / "fixture.json"
    fixture.write_text(json.dumps({**BINDINGS, "old_post_id": old_id}))
    with pytest.raises(ValueError, match="old_post_id"):
        run(fixture, tmp_path / "output", SAME_TEXT)


def test_fixed_text_control_keeps_exact_assertion_types(tmp_path):
    altered = tmp_path / "altered.yaml"
    altered.write_text(SAME_TEXT.read_text().replace('field: id, value: ""', 'field: id, value: 0'))
    with pytest.raises(ValueError, match="approved four steps"):
        bind_declaration(altered, BINDINGS, tmp_path)


@pytest.fixture
def page_report(tmp_path):
    """Execute the pinned four-step plan against in-memory observations only."""
    from refracto import ports
    from refracto.runner import Adapters, run_scenario
    from tests.fakes import FakeAuth, FakeNormalizer, FakeRecorder, FakeUi

    bound = bind_declaration(SAME_TEXT, BINDINGS, tmp_path)
    plan = load_scenario(bound)
    message = next(i.value for i in plan.inputs if i.kind == "message")
    request = ports.RequestSpec("POST", "posts", {"channel_id": "channel", "message": message})
    response = ports.RecordedResponse(201, {}, {"id": "new", "user_id": "member", **request.body},
                                      "", None, request)
    page = {
        "channel.view": {"anonymous": [{"fields": {"path": BINDINGS["channel_path"]}}]},
        "channel.composer": {"anonymous": [{"fields": {"value": message}}]},
        "channel.posts": {"identified": [{"id": "new", "fields": {"post_id": "new", "message": message}}]},
    }
    view, sending = FakeUi(page), FakeUi(page, [request], [response])

    def perform(_, context, permit):
        driver = sending if permit.step_id == "send" else view
        return driver.perform_step(context, permit)

    ui = FakeUi(scripts=[perform] * len(plan.steps))
    bundle = Adapters(FakeAuth(), None, None, ui, FakeRecorder, None, FakeNormalizer())
    report = run_scenario(bound, bundle, projections=("e2e",))
    assert report.passed
    assert len(report.domains[0].checks) == 14
    return plan, report


@pytest.mark.parametrize("defect", [
    "same-name", "different-name", "missing", "extra", "wrong-step", "wrong-point", "wrong-name",
    "unlinked", "foreign-link", "multiple-links", "missing-inventory", "false-index",
    "missing-step", "duplicate-step", "step-order", "wrong-projection", "non-boolean", "failed",
    "wrong-attempt", "extra-attempt",
])
def test_page_audit_needs_each_successful_declaration_once(page_report, defect):
    from dataclasses import replace
    from examples.mattermost_api.channel_audit import checks_complete
    from examples.mattermost_api.channel_message import STEPNAMES

    plan, report = page_report
    domain, = report.domains
    assert checks_complete(plan, domain, STEPNAMES)
    send = domain.steps[2]
    final = send.checks[-1]
    if defect == "same-name":
        assert final.check == send.checks[-2].check == "field_equals"
        send.checks[-1] = copy.copy(send.checks[-2])
    elif defect == "different-name":
        send.checks[-1] = copy.copy(send.checks[0])
    elif defect == "missing":
        send.checks.pop()
    elif defect == "extra":
        send.checks.append(copy.copy(final))
    elif defect == "wrong-step":
        final.step = "other"
    elif defect == "wrong-point":
        final.point = "frontend"
    elif defect == "wrong-name":
        final.check = "has"
    elif defect == "unlinked":
        final.declarations = ()
    elif defect == "foreign-link":
        final.declarations = (replace(final.declarations[0], step_id="other"),)
    elif defect == "multiple-links":
        final.declarations *= 2
    elif defect == "missing-inventory":
        send.declared_checks = send.declared_checks[:-1]
        send.checks.pop()
    elif defect == "false-index":
        send.checks[0].declarations = (replace(send.checks[0].declarations[0], index=False),)
    elif defect == "missing-step":
        domain.steps.pop()
    elif defect == "duplicate-step":
        domain.steps.append(domain.steps[-1])
    elif defect == "step-order":
        domain.steps.reverse()
    elif defect == "wrong-projection":
        domain.projection = "frontend"
    elif defect == "wrong-attempt":
        final.attempt_index = 1
    elif defect == "extra-attempt":
        send.attempts = 2
    elif defect == "non-boolean":
        final.ok = 1
    elif defect == "failed":
        final.ok = False
    assert not checks_complete(plan, domain, STEPNAMES)


def test_page_native_steps_retain_locations_and_only_safe_diagnostics(page_report):
    from examples.mattermost_api.channel_message import native_steps

    _, report = page_report
    domain, = report.domains
    send = domain.steps[2]
    send.status, send.detail = "ERROR", "private-marker"
    send.resolved_bindings["message"] = "private-marker"
    send.checks[0].detail = "private-marker"
    steps = native_steps(domain)
    assert "private-marker" not in json.dumps(steps)
    assert steps["send"]["reason"] == "execution_error"
    assert steps["send"]["declared_checks"][-1]["index"] == 5
    assert steps["send"]["checks"][-1]["declarations"] == [steps["send"]["declared_checks"][-1]]
    assert send.detail == "private-marker"


@pytest.mark.parametrize("case", ["complete", "duplicate", "error", "different-physical-route"])
def test_experimental_page_audit_never_rewrites_core_or_accepts_incomplete_checks(
        page_report, tmp_path, monkeypatch, case):
    import sys
    from types import SimpleNamespace
    from examples.mattermost_api import channel_message as pilot

    plan, report = page_report
    domain, = report.domains
    message = next(i.value for i in plan.inputs if i.kind == "message")
    record, = domain.provider_recordings
    record.actual_path = "/api/v4/other" if case == "different-physical-route" else "/api/v4/posts"
    if case == "duplicate":
        checks = domain.steps[2].checks
        checks[-1] = copy.copy(checks[-2])

    def post(identity):
        return {"id": identity, "fields": {"post_id": identity, "message": message}}

    old = "o" * 26
    observations = {"enter_message": {"rendered": {"channel.composer": {}}}}
    for step, before, after, rows in (
        ("enter_channel", "blank", "one", [post(old)]),
        ("reopen_channel", "one", "two", [post(old), post("new")]),
    ):
        observations[step] = {
            "context_id": "browser", "frame_id": "tab", "new_document": True,
            "document_before": before, "document_after": after, "timeline_complete": True,
            "rendered": {"channel.posts": {"identified": rows}, "channel.view": {}, "channel.composer": {}},
        }
    ui = SimpleNamespace(observations=observations, diagnostic_posts=[])
    monkeypatch.setitem(sys.modules, "examples.mattermost_api.channel_page", SimpleNamespace(
        ChannelPageAuth=lambda *_: None, ChannelPageUi=lambda *_: ui))
    health = SimpleNamespace(status=200, headers=[("X-Version-Id", "11.11.4")])
    monkeypatch.setattr(pilot.MattermostHttp, "exchange", lambda *_: health)

    def execute(loaded, adapters, **kwargs):
        assert loaded.id == plan.id and kwargs["projections"] == ("e2e",)
        if case == "error":
            raise type("private-marker-name", (Exception,), {})("private-marker-message")
        return report

    monkeypatch.setattr(pilot, "_run_loaded_scenario", execute)
    fixture = tmp_path / "input.json"
    fixture.write_text(json.dumps({**BINDINGS, "old_post_id": old, "server_version": "11.11.4",
                                   "base_url": "http://127.0.0.1:8065", "storage_state": {"cookies": []}}))
    outcome = run(fixture, tmp_path / "output", SAME_TEXT)
    assert outcome["verdict_scope"] == "experimental_page_audit"
    assert outcome["integrity"] and outcome["strict_pass"] is (case == "complete")
    assert "private-marker" not in (tmp_path / "output" / "result.json").read_text()
    if case == "error":
        assert outcome["runner_error_type"] == "pilot_execution_error" and outcome["native_status"] is None
    else:
        assert outcome["native_status"] == report.status == "PASSED"
        assert outcome["checks_complete"] is (case != "duplicate")
        assert outcome["status"] == ("PASS" if case == "complete" else UNKNOWN)


def test_page_audits_never_copy_an_unverified_diagnostic_into_evidence():
    from examples.mattermost_api.channel_edit import export_observations

    raw = {"inspect": {"timeline_complete": False, "safe_reason": "unreviewed diagnostic"}}
    for export in (page_observations, export_observations):
        assert export(raw) == {"inspect": {"timeline_complete": False, "rendered": {}}}
