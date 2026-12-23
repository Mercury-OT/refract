"""Runner faults outside step execution expose only a safe failure category."""
from dataclasses import fields

import pytest

from refracto.runner import Adapters, run_flow, run_scenario
from tests.fakes import FakeApi, FakeUi
from tests.test_flow_runtime import adapters, flow_path, request, scenario


@pytest.mark.parametrize("flow", [False, True])
@pytest.mark.parametrize("projection, port, occurrence", [
    *[("e2e", field.name, 1) for field in fields(Adapters)],
    ("frontend", "ui", 2), ("frontend", "normalizer", 2), ("frontend", "auth", 1),
    ("e2e", "ui", 2), ("e2e", "normalizer", 2),
    ("contract", "normalizer", 3),
])
def test_runner_guards_preflight_execution_and_replay_lookups(tmp_path, flow, projection, port, occurrence):
    path = flow_path(tmp_path, [scenario("example", [request("one")])])
    bundle = adapters()
    bundle.ui = FakeUi()
    accesses = []

    class Bundle:
        def __getattr__(self, name):
            if name == port:
                accesses.append(name)
                if len(accesses) == occurrence:
                    raise RuntimeError("private lookup detail")
            return getattr(bundle, name)

    projections = ("backend", "contract") if projection == "contract" else (projection,)
    with pytest.raises(ValueError, match=r"^Adapter lookup failed \(RuntimeError\)$") as caught:
        (run_flow if flow else run_scenario)(
            path if flow else tmp_path / "source-0.yaml", Bundle(), projections=projections)
    assert caught.value.__context__ is None and caught.value.__cause__ is None
    assert accesses == [port] * occurrence
    assert len(bundle.api.sent) == (1 if projection == "contract" else 0)
    assert bundle.ui.open_calls == 0


def test_flow_replay_copy_failure_is_sanitized_without_retrying_live_requests(tmp_path):
    path = flow_path(tmp_path, [scenario("example", [request("one")])])

    class Fragile:
        expired = False

        def __deepcopy__(self, memo):
            if self.expired:
                raise RuntimeError("private replay detail")
            return self

    payload = Fragile()

    class Api(FakeApi):
        def send(self, spec, session):
            if self.sent:
                # The second projection expires the backend recording. Only
                # replay copies that recording after the live actions finish.
                payload.expired = True
                self.responses = {}
            return super().send(spec, session)

    def execute(projections):
        payload.expired = False
        api = Api({("POST", "one"): {"json": {"success": True, "data": {"extra": payload}}}})
        try:
            return run_flow(path, adapters(api=api), projections=projections)
        finally:
            assert payload.expired and [item.path for item in api.sent] == ["one", "one"]

    assert execute(("backend", "e2e")).status == "PASSED"
    with pytest.raises(ValueError, match=r"^Execution copy failed \(RuntimeError\)$") as caught:
        execute(("backend", "e2e", "contract"))
    assert caught.value.__context__ is None and caught.value.__cause__ is None
