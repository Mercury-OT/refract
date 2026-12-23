"""API evidence must match the outbound request both before and after copying."""
import pytest

from refracto.report import BLOCKED, ERROR, FAILED
from tests.fakes import FakeApi
from tests.test_execution_evidence_repairs import Probe, adapters, declaration, run


@pytest.mark.parametrize("projection", ["backend", "e2e"])
@pytest.mark.parametrize("polling", [False, True])
@pytest.mark.parametrize("when", ["before", "during"])
@pytest.mark.parametrize("field,reason", [
    ("path", "API request/response pairing mismatch"),
    ("fixture", "live API response cannot contain a mock fixture marker"),
    ("trace", "API response trace mismatch"),
])
def test_driver_copy_cannot_hide_or_introduce_wrong_identity(
        tmp_path, projection, polling, when, field, reason):
    copies = []

    class Api(FakeApi):
        def send(self, spec, session):
            response = super().send(spec, session)
            original_trace = response.trace_id

            def change(invalid):
                if field == "path":
                    response.request.path = "other" if invalid else "records"
                elif field == "fixture":
                    response.mock_fixture_id = "fixture" if invalid else None
                else:
                    response.trace_id = "other" if invalid else original_trace

            class Headers(dict):
                def __deepcopy__(self, memo):
                    # Headers are copied before the request, fixture and trace.
                    # The original and its copy will agree even after the change.
                    copies.append(True)
                    change(when == "during")
                    return Headers()

            response.headers = Headers()
            change(when == "before")
            return response

    api, probe = Api(), Probe()
    report = run(tmp_path, declaration(polling=polling), adapters(api, probe), projection)
    domain, = report.domains
    first, later = domain.steps
    assert report.status == FAILED and not report.passed
    assert (first.status, first.detail) == (ERROR, reason)
    assert (later.status, later.blocked_by) == (BLOCKED, ["read"])
    assert not domain.provider_recordings and not probe.calls
    assert len(api.sent) == 1
    assert copies == ([] if when == "before" else [True])
