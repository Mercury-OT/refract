"""Synthetic failures at execution boundaries must never carry exception data."""
from dataclasses import asdict
from pathlib import Path
from types import SimpleNamespace

import pytest

from refracto import asyncwait, ports
from refracto.declaration.binding import DependencyUnavailable
from refracto.report import BLOCKED, ERROR, FAILED, PASSED
from refracto.runner import PollConfig, run_flow, run_scenario
from tests.fakes import FakeAuth, FakeRecorder
from tests.test_execution_evidence_repairs import Clock, adapters, declaration, run
from tests.test_file_upload_core import adapters as upload_adapters, write as write_upload
from tests.test_flow_runtime import flow_path, request, scenario
from tests.test_scenario_include import write_bundle


MARKER = "synthetic-private-marker"
LIVE = pytest.mark.parametrize("projection", ["backend", "e2e"])


def assert_safe_failure(report):
    assert report.status == FAILED and not report.passed
    assert any(s.status == ERROR and s.detail for d in report.domains for s in d.steps)
    # repr(report) and localize() alone omit step errors. The marker occurs
    # only in the injected fault or the session, never in legitimate evidence.
    for output in (asdict(report), report, report.localize(), report.degradations()):
        assert MARKER not in repr(output)


@LIVE
@pytest.mark.parametrize("shape", ["ordinary", "headers", "poll"])
def test_session_data_in_driver_error_never_reaches_serialized_step(tmp_path, projection, shape):
    class Auth(FakeAuth):
        def session(self, user):
            return ports.UserSession(principal_id=self.identify(user),
                authentication_id="one", credentials={"access_token": MARKER})

    def send(spec, credentials):
        sent.append(spec.path)
        raise ConnectionError("access_token=" + credentials["access_token"])

    sent = []
    bundle = adapters()
    bundle.auth, bundle.api.send = Auth(), send
    raw = declaration(state=False, polling=shape == "poll")
    if shape == "headers":
        raw["steps"][0]["do"]["request"]["headers"] = {"If-Match": "v1"}
    report = run(tmp_path, raw, bundle, projection)
    assert sent == ["records"]
    first, later = report.domains[0].steps
    assert (first.status, later.status, later.blocked_by) == (ERROR, BLOCKED, ["read"])
    assert_safe_failure(report)
    # Isolated core runs can omit examples. When present, exercise the real
    # serializer in memory, without provisioning any product or environment.
    if (Path(__file__).resolve().parents[1] / "examples").is_dir():
        from examples.mattermost_api.run import serialize_report
        assert MARKER not in repr(serialize_report(report))
    if shape == "ordinary":
        assert "ConnectionError" in first.detail


@LIVE
@pytest.mark.parametrize("where", ["send", "observe", "last_observe", "normalize", "now", "sleep"])
def test_polling_failures_are_sanitized_including_final_state_read(tmp_path, projection, where):
    clock, bundle, calls = Clock(), adapters(), []

    def fail(*args):
        calls.append(where)
        raise RuntimeError(MARKER)

    def observe(trace_id):
        if where == "last_observe" and not calls:
            calls.append("first")
            return ports.StateFacts(trace_id)
        return fail()

    state = where in ("observe", "last_observe")
    raw = declaration(state=state, polling=not state)
    if where == "send":
        bundle.api.send = fail
    if where == "normalize":
        bundle.normalizer.normalize = fail
    if where == "sleep":
        raw["steps"][0]["expect"]["response"] = [{"check": "status_equals", "value": 201}]
    bundle.state = SimpleNamespace(observe=observe)
    report = run(tmp_path, raw, bundle, projection,
                 now=fail if where == "now" else clock.now,
                 sleep=fail if where == "sleep" else clock.sleep,
                 poll_config=PollConfig(timeout=1, interval=1))
    assert calls == (["first", where] if where == "last_observe" else [where])
    assert [s.status for s in report.domains[0].steps] == [ERROR, BLOCKED]
    assert_safe_failure(report)


@LIVE
@pytest.mark.parametrize("seam", ["record", "first_read", "second_read"])
@pytest.mark.parametrize("upload", [False, True])
def test_recorder_failures_including_second_read_after_headerless_upload(
        tmp_path, projection, seam, upload):
    class Recorder(FakeRecorder):
        reads = writes = 0

        def record(self, response):
            self.writes += 1
            if seam == "record":
                raise ValueError(MARKER)
            super().record(response)

        def responses(self):
            self.reads += 1
            if self.reads == (1 if seam == "first_read" else 2):
                raise ValueError(MARKER)
            return super().responses()

    recorder = Recorder()
    bundle = upload_adapters(recorder=lambda: recorder)
    path = write_upload(tmp_path) if upload else write_bundle(tmp_path)[0]
    report = run_scenario(path, bundle, projections=(projection,))
    assert recorder.writes == 1
    assert recorder.reads == {"record": 0, "first_read": 1, "second_read": 2}[seam]
    step = report.domains[0].steps[-1]
    expected_id = "upload" if upload else "setup/create"
    if projection == "backend" and seam == "second_read":
        expected_id = "_recorder"
    assert step.step_id == expected_id
    assert_safe_failure(report)


def test_contract_replay_never_exposes_second_normalization_fault(tmp_path):
    bundle = adapters()
    normalize = bundle.normalizer.normalize
    calls = []

    def replay_fault(response):
        calls.append(response.step_id)
        if len(calls) == 2:
            raise ValueError(MARKER)
        return normalize(response)

    bundle.normalizer.normalize = replay_fault
    path, _ = write_bundle(tmp_path)
    report = run_scenario(path, bundle, projections=("backend", "contract"))
    assert calls == ["setup/create", "setup/create"]
    assert report.domains[0].status == PASSED and report.domains[1].steps[0].status == ERROR
    assert_safe_failure(report)


def two_nodes(tmp_path):
    return flow_path(tmp_path, [scenario("first", [request("one")]),
                                scenario("second", [request("two")])])


def test_final_recorder_failure_is_safe_in_both_flow_and_contract_copy(tmp_path):
    class Recorder(FakeRecorder):
        reads = 0

        def responses(self):
            self.reads += 1
            if self.reads == 3:
                raise ValueError(MARKER)
            return super().responses()

    bundle = adapters()
    recorder = Recorder()
    bundle.recorder_factory = lambda: recorder
    report = run_flow(two_nodes(tmp_path), bundle, projections=("backend", "contract"))
    assert recorder.reads == 3 and len(bundle.api.sent) == 2
    original, copied = (d.steps[-1] for d in report.scenarios[1].domains)
    assert original.step_id == "_recorder" and original.status == ERROR
    assert copied == original and copied is not original
    assert_safe_failure(report)


@LIVE
@pytest.mark.parametrize("flow", [False, True])
def test_factory_failure_remains_an_unsuccessful_invocation_without_a_report(tmp_path, projection, flow):
    def factory():
        raise ConnectionError(MARKER)

    bundle = adapters()
    bundle.recorder_factory = factory
    path = two_nodes(tmp_path) if flow else write_bundle(tmp_path)[0]
    with pytest.raises(ValueError) as caught:
        (run_flow if flow else run_scenario)(path, bundle, projections=(projection,))
    assert not bundle.api.sent
    assert MARKER not in str(caught.value)
    assert caught.value.__cause__ is None
    assert caught.value.__suppress_context__ or caught.value.__context__ is None


@LIVE
@pytest.mark.parametrize("fault", ["dependency", "timeout", "format"])
def test_driver_cannot_supply_control_flow_or_diagnostic_text(tmp_path, projection, fault):
    calls = []

    def forbidden(self):
        calls.append("format")
        raise AssertionError("unexpected exception formatting")

    fault_class = type(MARKER, (ValueError,), {"__str__": forbidden, "__repr__": forbidden})

    def send(spec, session):
        calls.append("send")
        if fault == "dependency":
            raise DependencyUnavailable(MARKER, [MARKER])
        if fault == "timeout":
            raise asyncwait.WaitTimeout(MARKER)
        raise fault_class(MARKER) from ValueError(MARKER)

    bundle = adapters()
    bundle.api.send = send
    raw = declaration(state=False, polling=True)
    raw["steps"][0]["poll"]["on_timeout"] = "SKIP"
    report = run(tmp_path, raw, bundle, projection)
    assert calls == ["send"]
    first, later = report.domains[0].steps
    assert first.status == ERROR and not first.blocked_by
    assert later.status == BLOCKED and later.blocked_by == ["read"]
    assert_safe_failure(report)


@LIVE
@pytest.mark.parametrize("in_driver", [True, False])
def test_same_error_type_preserves_only_core_pairing_diagnostic(tmp_path, projection, in_driver):
    bundle = adapters()
    original = bundle.api.send

    def send(spec, session):
        if in_driver:
            raise ValueError("API request/response pairing mismatch " + MARKER)
        response = original(spec, session)
        response.request.path = "wrong"
        return response

    bundle.api.send = send
    report = run(tmp_path, declaration(state=False), bundle, projection)
    assert_safe_failure(report)
    detail = report.domains[0].steps[0].detail
    assert ("pairing mismatch" in detail) is (not in_driver)


@LIVE
@pytest.mark.parametrize("fault", ["identify", "file_capability", "send", "raw_request"])
def test_property_failures_during_preflight_execution_and_evidence_checks(
        tmp_path, projection, fault):
    calls = []

    def fail(self):
        calls.append(fault)
        raise ValueError(MARKER)

    bundle = adapters()
    if fault == "identify":
        bundle.auth = type("Auth", (FakeAuth,), {"identify": property(fail)})()
    elif fault == "file_capability":
        bundle.api = type("Driver", (), {"supports_file_upload": property(fail)})()
    elif fault == "send":
        bundle.api = type("Driver", (), {"send": property(fail)})()
    else:
        raw = type("BadEvidence", (), {"request": property(fail)})()
        bundle.normalizer.normalize = lambda response: ports.NormalizedResponse(True, {}, 200, raw)

    if fault == "file_capability":
        report = run_scenario(write_upload(tmp_path), bundle, projections=(projection,))
    else:
        report = run(tmp_path, declaration(state=False), bundle, projection)
    assert calls == [fault]
    assert_safe_failure(report)


@LIVE
def test_explicit_wait_failure_cannot_leak_or_permit_later_action(tmp_path, projection):
    waits = []

    def sleep(duration):
        waits.append(duration)
        raise RuntimeError(MARKER)

    bundle = adapters()
    raw = declaration(state=False)
    raw["steps"][0] = {"id": "pause", "do": "wait", "duration": 50}
    report = run(tmp_path, raw, bundle, projection, sleep=sleep)
    assert waits == [0.05] and not bundle.api.sent
    assert [s.status for s in report.domains[0].steps] == [ERROR, BLOCKED]
    assert_safe_failure(report)


@LIVE
@pytest.mark.parametrize("hook", ["getter", "copy"])
@pytest.mark.parametrize("subclass", [False, True])
@pytest.mark.parametrize("constructor", ["ordinary", "fixed"])
def test_returned_object_cannot_inject_core_diagnostic(tmp_path, projection, hook, subclass, constructor):
    from refracto.errors import CoreError

    calls = []
    error_type = type("ClaimedCoreError", (CoreError,), {}) if subclass else CoreError

    fault = error_type.fixed if constructor == "fixed" else error_type

    class Evidence:
        @property
        def request(self):
            calls.append("getter")
            raise fault(MARKER)

        def __deepcopy__(self, memo):
            calls.append("copy")
            raise fault(MARKER)

    bundle = adapters()
    if hook == "getter":
        bundle.normalizer.normalize = lambda response: ports.NormalizedResponse(True, {}, 200, Evidence())
    else:
        bundle.resolve_request = lambda action: ports.RequestSpec(action.method, action.path, Evidence())
    report = run(tmp_path, declaration(state=False), bundle, projection)
    assert calls == [hook]
    assert len(bundle.api.sent) == (1 if hook == "getter" else 0)
    assert [s.status for s in report.domains[0].steps] == [ERROR, BLOCKED]
    assert_safe_failure(report)

@LIVE
@pytest.mark.parametrize("flow", [False, True])
def test_runner_port_lookup_cannot_disclose_external_errors(tmp_path, projection, flow):
    bundle = adapters()

    class RaisingPorts:
        def __getattr__(self, name):
            if name == "resolve_request":
                raise RuntimeError(MARKER)
            return getattr(bundle, name)

    path = two_nodes(tmp_path) if flow else write_bundle(tmp_path)[0]
    with pytest.raises(ValueError, match=r"^Adapter lookup failed \(RuntimeError\)$") as caught:
        (run_flow if flow else run_scenario)(path, RaisingPorts(), projections=(projection,))
    assert not bundle.api.sent
    assert caught.value.__context__ is None and MARKER not in str(caught.value)


def test_reviewed_execution_diagnostics_match_the_closed_vocabulary():
    import ast
    import refracto
    from refracto._diagnostics import FIXED, OPERATIONS

    for path in Path(refracto.__file__).parent.rglob("*.py"):
        for call in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(call, ast.Call):
                continue
            name = getattr(call.func, "id", None)
            if getattr(call.func, "attr", None) == "fixed":
                code, vocabulary = call.args[0], FIXED
            elif name in ("call_external", "_call_action_port", "call_method", "diagnostic", "_timing"):
                code, vocabulary = call.args[int(name == "diagnostic")], OPERATIONS
            else:
                continue
            if isinstance(code, ast.Constant):
                assert code.value in vocabulary, (path.name, call.lineno, code.value)


def test_rendering_revalidates_the_closed_code_even_after_construction():
    from refracto.errors import CoreError, diagnostic

    error = CoreError.fixed("state trace mismatch")
    error._core_reason = MARKER
    assert diagnostic(error, "UI step") == "UI step failed (ValueError)"
    assert diagnostic(error, MARKER) == "Execution failed"
