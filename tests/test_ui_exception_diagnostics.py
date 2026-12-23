"""Exercise exception boundaries in both UI projections with synthetic evidence."""
import dataclasses

import pytest

from refracto import ports
from refracto.errors import CoreError
from refracto.runner import PollConfig
from tests import test_flow_ui as flow
from tests.fakes import FakeRecorder
from tests.ui_support import ScriptedUi, run, scenario


MARKER = "private-ui-fault-marker"


def assert_safe(domain):
    assert domain.status == "FAILED" and not domain.passed
    assert MARKER not in repr(dataclasses.asdict(domain))


@pytest.mark.parametrize("mode", ["mock", "live"])
@pytest.mark.parametrize("method", ["supports_stepwise_mode", "open_stepwise", "perform_step",
                                     "close_stepwise"])
def test_ui_method_lookup_is_inside_boundary(mode, method):
    attempts = []

    def unavailable(self):
        attempts.append(method)
        raise ConnectionError(MARKER)

    driver = type("Driver", (ScriptedUi,), {method: property(unavailable)})()
    result = run(scenario(count=1), driver, mode=mode)
    assert attempts == [method]
    assert result.steps[0].status == "ERROR"
    assert_safe(result)
    assert "ConnectionError" in result.steps[0].detail


@pytest.mark.parametrize("mode", ["mock", "live"])
def test_mode_check_cannot_impersonate_core_validation(mode):
    class Driver(ScriptedUi):
        def supports_stepwise_mode(self, mode):
            raise ValueError("primitive UI capability not supported")

    ui = Driver()
    result = run(scenario(), ui, mode=mode)
    assert [step.status for step in result.steps] == ["ERROR", "BLOCKED"]
    assert result.steps[0].detail == "UI mode failed (ValueError)"
    assert not ui.open_calls and not ui.permits

    ui.supports_stepwise_mode = lambda mode: False
    result = run(scenario(), ui, mode=mode)
    assert result.steps[0].detail == "primitive UI capability not supported"


def test_mock_plan_copy_failure_is_a_safe_preflight_error():
    class BrokenFixture:
        def __deepcopy__(self, memo):
            raise ValueError(MARKER)

    ui = ScriptedUi()
    plan = ui.plan()
    plan[0].response["field"] = BrokenFixture()
    result = run(scenario(), ui, mode="mock", mock_plan=plan)
    assert_safe(result)
    assert [step.status for step in result.steps] == ["ERROR", "BLOCKED"]
    assert not ui.open_calls and not ui.permits


@pytest.mark.parametrize("mode", ["mock", "live"])
@pytest.mark.parametrize("hook", ["copy", "comparison"])
def test_evidence_hook_failure_does_not_format_exception(mode, hook):
    invoked, formatted = [], []

    class Fault(ValueError):
        def __str__(self):
            formatted.append("str")
            raise RuntimeError(MARKER)

        def __repr__(self):
            formatted.append("repr")
            raise RuntimeError(MARKER)

    class BadValue:
        def __deepcopy__(self, memo):
            invoked.append("copy")
            raise Fault(MARKER)

        def __eq__(self, other):
            if hook == "copy":
                return self is other
            invoked.append("comparison")
            raise Fault(MARKER)

    def broken(index, result, permit):
        traffic = result.evidence.traffic[0]
        if hook == "comparison":
            traffic.request.body = traffic.response.request.body = {"flag": BadValue()}
        else:
            traffic.response.text = BadValue()
        return result

    ui = ScriptedUi(mutate=broken)
    result = run(scenario(), ui, mode=mode)
    assert [step.status for step in result.steps] == ["ERROR", "BLOCKED"]
    assert result.steps[1].blocked_by == ["s0"]
    assert invoked == [hook] and not formatted
    assert len(ui.permits) == ui.close_calls == 1
    assert_safe(result)


class BrokenSnapshot(ScriptedUi):
    def snapshot(self, context):
        raise TimeoutError(MARKER)

    def close_stepwise(self, context):
        super().close_stepwise(context)
        raise OSError(MARKER)


WAIT = {"id": "wait", "do": "wait", "duration": 0,
        "expect": {"ui": [{"check": "visible", "anchor": "rows"}]}}


def with_wait(index):
    document = scenario()
    step = document.steps[index]
    document.steps[index] = dataclasses.replace(
        step, action="wait", duration=0, request=None, request_asserted=False,
        target=None, expect=dataclasses.replace(step.expect, response=[]))
    return document


@pytest.mark.parametrize("mode", ["mock", "live"])
def test_wait_callback_cannot_supply_trusted_diagnostic(mode):
    def broken_wait(seconds):
        raise CoreError(MARKER)

    driver = ScriptedUi()
    result = run(with_wait(0), driver, mode=mode, sleep=broken_wait)
    assert_safe(result)
    assert [step.status for step in result.steps] == ["ERROR", "BLOCKED"]
    assert "UI wait" in result.steps[0].detail
    assert not driver.open_calls and not driver.permits


@pytest.mark.parametrize("projection", ["frontend", "e2e"])
def test_flow_retains_safe_snapshot_and_separate_cleanup_failure(tmp_path, projection):
    path = flow.flow_path(tmp_path, [flow.scenario("start", [flow.click("submit")]),
                                     flow.scenario("finish", [WAIT])])
    driver = BrokenSnapshot(count=1)
    report, _ = flow.execute(path, driver, projection=projection)
    first, last = report.scenarios
    assert first.passed and not last.passed and not report.passed
    assert_safe(last.domains[0])
    primary, cleanup = last.domains[0].steps
    assert primary.status == cleanup.status == "ERROR"
    assert primary.detail == "UI snapshot failed (TimeoutError)"
    assert cleanup.step_id.startswith("@flow-close:")
    assert "UI close failed (OSError)" in cleanup.detail
    assert driver.open_calls == driver.close_calls == 1


@pytest.mark.parametrize("mode", ["mock", "live"])
def test_scenario_keeps_both_safe_diagnostics_on_a_single_step(mode):
    driver = BrokenSnapshot()
    result = run(with_wait(1), driver, mode=mode)
    assert_safe(result)
    assert [item.status for item in result.steps] == ["PASSED", "ERROR"]
    assert "UI snapshot failed (TimeoutError)" in result.steps[-1].detail
    assert "UI close failed (OSError)" in result.steps[-1].detail
    assert driver.open_calls == driver.close_calls == 1


@pytest.mark.parametrize("method", ["record", "responses"])
def test_live_ui_recorder_failure_never_exposes_exception_text(method):
    recorder = FakeRecorder()

    def unavailable(*args):
        raise ConnectionError(MARKER)

    setattr(recorder, method, unavailable)
    result = run(scenario(), ScriptedUi(), recorder=recorder)
    assert_safe(result)
    assert "Recorder" in result.steps[0].detail
    assert [step.status for step in result.steps] == ["ERROR", "BLOCKED"]
    assert not result.provider_recordings


@pytest.mark.parametrize("final_read", [False, True])
def test_live_ui_guards_initial_and_post_timeout_observation(final_read):
    class State:
        calls = 0

        def observe(self, trace_id):
            self.calls += 1
            if self.calls == 1 and final_read:
                return ports.StateFacts(trace_id)
            raise RuntimeError(MARKER)

    state = State()
    clock = iter([0, 1])
    result = run(scenario(state=True), ScriptedUi(), state=state,
                 poll_config=PollConfig(timeout=1, interval=1), now=clock.__next__)
    assert state.calls == 1 + final_read
    assert_safe(result)
    assert [step.status for step in result.steps] == ["ERROR", "BLOCKED"]
