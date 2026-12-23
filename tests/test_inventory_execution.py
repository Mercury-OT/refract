"""Only retained observations may link to their exact declaration positions."""
import pytest

from refracto import ports
from refracto.declaration.model import Assertion
from refracto.report import BLOCKED, DEGRADED, ERROR, FAILED, PASSED, SKIPPED
from refracto.runner import PollConfig, run_scenario
from tests import test_business_headers as headers
from tests import test_object_state_runtime as objects
from tests.test_execution_evidence_repairs import Clock, Probe as SpanProbe, adapters
from tests.ui_support import ScriptedUi, run as run_ui, scenario as ui_scenario


def locations(result):
    return [(item.point, item.index, item.check) for item in result.declared_checks]


def assert_links(result, positions, attempts=None):
    assert [check.declarations for check in result.checks] == [
        (result.declared_checks[i],) for i in positions
    ]
    assert [check.attempt_index for check in result.checks] == (
        attempts if attempts is not None else [None] * len(positions))
    for check in result.checks:
        source, = check.declarations
        assert (source.step_id, source.point, source.check) == (result.step_id, check.point, check.check)


@pytest.mark.parametrize("projection", ["backend", "e2e"])
@pytest.mark.parametrize("state,objects_available", [(True, True), (False, True), (True, False)])
def test_grouped_object_checks_keep_original_positions_when_spans_or_objects_are_skipped(
        tmp_path, projection, state, objects_available):
    span = {"check": "span_exists", "span": "record.read"}
    step = objects.api_step(checks=[
        objects.check(identity=1), span, objects.check(identity=2), dict(span),
        objects.check(identity=1, value="private-expected"),
    ])
    probe, trace = objects.Probe(), SpanProbe()
    bundle = adapters(state=trace if state else None)
    bundle.object_state = probe if objects_available else None
    report = run_scenario(objects.write(tmp_path, [step]), bundle, projections=(projection,))
    result, = report.domains[0].steps
    assert report.status == (FAILED if objects_available else DEGRADED)
    assert locations(result) == [
        ("response", 0, "success"), ("backend_state", 0, "object_field_equals"),
        ("backend_state", 1, "span_exists"), ("backend_state", 2, "object_field_equals"),
        ("backend_state", 3, "span_exists"), ("backend_state", 4, "object_field_equals"),
    ]
    # The span checks run together. Two checks on object 1 share their read.
    assert_links(result, [0] + ([2, 4] if state else []) + ([1, 5, 3] if objects_available else []))
    if objects_available:
        assert [check.ok for check in result.checks[-3:]] == [True, False, True]
    assert len(bundle.api.sent) == 1 and len(trace.calls) == int(state)
    assert [q.id for q in probe.queries] == ([1, 2] if objects_available else [])
    assert "private-expected" not in repr(result.declared_checks)


@pytest.mark.parametrize("projection", ["backend", "e2e"])
@pytest.mark.parametrize("outcome", ["ready", "FAIL", "SKIP"])
def test_http_retries_preserve_actual_header_and_terminal_check_attempts(tmp_path, projection, outcome):
    class PollApi(headers.ObservedApi):
        def send(self, spec, session):
            response = super().send(spec, session)
            response.json = {"success": outcome == "ready" and len(self.sent) == 2}
            return response

    step = objects.api_step(checks=[
        {"check": "span_exists", "span": "record.read"}, objects.check()
    ])
    step["do"]["request"]["headers"] = {"X-Key": "private-header"}
    step["poll"] = {"on_timeout": "SKIP" if outcome == "SKIP" else "FAIL"}
    bundle = adapters(api=PollApi([("X-Key", "private-header")]), state=SpanProbe())
    bundle.object_state = objects.Probe()
    clock = Clock()
    report = run_scenario(objects.write(tmp_path, [step]), bundle, projections=(projection,),
                          poll_config=PollConfig(1, 1), now=clock.now, sleep=clock.sleep)
    result, = report.domains[0].steps
    assert result.status == {"ready": PASSED, "FAIL": FAILED, "SKIP": SKIPPED}[outcome]
    assert result.attempts == len(bundle.api.sent) == 2
    assert locations(result) == [
        ("request", 0, "headers"), ("response", 0, "success"),
        ("backend_state", 0, "span_exists"), ("backend_state", 1, "object_field_equals"),
    ]
    tail = {"ready": [1, 2, 3], "FAIL": [1], "SKIP": []}[outcome]
    assert_links(result, [0, 0] + tail, [0, 1] + [1] * len(tail))
    assert len(bundle.state.calls) == len(bundle.object_state.queries) == int(outcome == "ready")
    assert "private-header" not in repr(result.declared_checks)


@pytest.mark.parametrize("mode", ["live", "mock"])
def test_browser_headers_belong_to_one_request_check_while_backend_has_separate_check(mode):
    scenario = headers.load(headers.request(business={"X-Key": "private-header"}, ui=True))

    def observed(index, outcome, permit):
        evidence = outcome.evidence
        for response in [t.response for t in evidence.traffic] + evidence.mock_recordings:
            response.request_header_items = [("X-Key", "private-header")]
        return outcome

    ui = ScriptedUi(count=1, requests=[[ports.RequestSpec("GET", "read")]], mutate=observed)
    result, = run_ui(scenario, ui, mode=mode, auth=None).steps
    assert result.status == PASSED
    assert locations(result) == [("request", 0, "request"), ("response", 0, "success")]
    assert_links(result, [0, 1])
    api = headers.ObservedApi([("X-Key", "private-header")])
    projected, = headers.execute(scenario, api=api).steps
    assert projected.status == PASSED
    assert locations(projected) == [
        ("request", 0, "request"), ("request", 1, "headers"), ("response", 0, "success")
    ]
    assert_links(projected, [0, 1, 2])
    assert len(api.sent) == len(ui.permits) == 1


@pytest.mark.parametrize("mode", ["live", "mock"])
@pytest.mark.parametrize("failure", ["preflight", "error", "skip", None])
def test_direct_ui_inventory_is_independent_of_execution_and_probe_scope(mode, failure):
    scenario = ui_scenario(state=True)
    for step in scenario.steps:
        step.expect.response.append(Assertion("has", {"field": "name"}))
    ui = ScriptedUi(terminal=(0, failure))
    if failure == "preflight":
        ui.supports_stepwise_mode = lambda mode: False
    domain = run_ui(scenario, ui, mode=mode)
    declared = [
        ("frontend", 0, "visible"), ("request", 0, "request"),
        ("response", 0, "success"), ("response", 1, "has"), ("response", 2, "has"),
    ]
    if mode == "live":
        declared.append(("backend_state", 0, "span_exists"))
    assert len(domain.steps) == 2
    assert [locations(s) for s in domain.steps] == [declared, declared]
    if failure:
        assert [s.status for s in domain.steps] == [SKIPPED if failure == "skip" else ERROR, BLOCKED]
        assert all(not s.checks for s in domain.steps)
        assert len(ui.permits) == int(failure != "preflight")
    else:
        assert domain.status == (DEGRADED if mode == "live" else PASSED)
        for step in domain.steps:
            assert_links(step, range(5))
            if mode == "mock":
                assert "backend_state is outside frontend mock scope" in step.not_checked


@pytest.mark.parametrize("projection", ["backend", "e2e"])
@pytest.mark.parametrize("outcome", ["ready", "timeout", "error"])
def test_repeated_object_observations_do_not_multiply_http_attempts_or_verdicts(
        tmp_path, projection, outcome):
    step = objects.api_step()
    step["object_poll"] = {"on_timeout": "FAIL"}
    bundle = adapters()

    def read(query):
        last = len(bundle.object_state.queries) == 2
        if last and outcome == "error":
            return objects.facts(query, complete=False)
        return objects.facts(query, "actual-name" if last and outcome == "ready" else "pending")

    bundle.object_state = objects.Probe(read)
    clock = Clock()
    report = run_scenario(objects.write(tmp_path, [step]), bundle, projections=(projection,),
                          poll_config=PollConfig(2, 1), now=clock.now, sleep=clock.sleep)
    result, = report.domains[0].steps
    assert result.status == {"ready": PASSED, "timeout": FAILED, "error": ERROR}[outcome]
    assert result.attempts == len(bundle.api.sent) == 1
    assert len(bundle.object_state.queries) == result.object_poll.attempts == 2
    assert locations(result) == [("response", 0, "success"), ("backend_state", 0, "object_field_equals")]
    assert_links(result, [0] if outcome == "error" else [0, 1])
