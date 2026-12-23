"""Only reviewed binding failures can supply blocker identities and details."""

from dataclasses import replace

import pytest

from refracto.declaration import binding, collections, field_comparison
from refracto.declaration.loader import _load_document
from refracto.declaration.model import ValueRef
from refracto.errors import CoreError
from tests.test_failure_continuation import document, request


def consumer():
    step = request("read", ["records", {"from_step": "create", "response_field": "id"}])
    return _load_document(document([request("create"), step])).steps[1]


@pytest.mark.parametrize("failure", [
    binding.DependencyUnavailable, binding.MissingDependency, binding.InvalidDependency,
])
def test_foreign_getter_cannot_forge_a_blocker(failure):
    class BrokenResponse:
        @property
        def fields(self):
            raise failure("private message", ["private source"])

    with pytest.raises(CoreError, match="Response binding failed") as caught:
        binding.resolve_bindings(consumer(), {"create": BrokenResponse()})
    assert "private" not in str(caught.value)
    assert not binding.is_dependency(caught.value)
    with pytest.raises(failure) as caught:
        BrokenResponse().fields
    assert not binding.is_dependency(caught.value)
    caught.value._binding_detail = "private message"
    assert not binding.is_dependency(caught.value)
    with pytest.raises(ValueError, match="expected a core binding failure"):
        binding.dependency_detail(caught.value)


@pytest.mark.parametrize("fields,reason", [({}, "not present"), ({"id": None}, "null value")])
def test_binding_failure_has_its_own_diagnostic_and_sources(fields, reason):
    from refracto.ports import NormalizedResponse

    with pytest.raises(binding.DependencyUnavailable) as caught:
        binding.resolve_bindings(consumer(), {"create": NormalizedResponse(True, fields, 201, None)})
    error = caught.value
    assert binding.is_dependency(error) and error.sources == ["create"]
    error.args = ("private message",)
    assert reason in binding.dependency_detail(error)
    assert "private" not in binding.dependency_detail(error)


@pytest.mark.parametrize("kind", ["field", "collection"])
def test_unexpected_lookup_error_is_not_formatted_as_a_check_result(kind):
    class Fault(LookupError, ValueError):
        def __str__(self):
            raise AssertionError("external string method was invoked")

    class BrokenLookup(dict):
        def __contains__(self, key):
            raise Fault("private message")

    ref = ValueRef("bind", "id")
    bad = BrokenLookup(id=22)
    with pytest.raises(Fault):
        if kind == "field":
            field_comparison.resolve_expected(ref, bound_values=bad)
        else:
            collections.evaluate({}, "records", {"id": ref}, 1, bound_values=bad)


def test_missing_references_retain_specific_core_diagnostics():
    ref = ValueRef("bind", "id")
    value, error = field_comparison.resolve_expected(ref)
    assert value is None and "has no resolved value" in error
    ok, detail = collections.evaluate({}, "records", {"id": ref}, 1)
    assert not ok and error in detail


def _nested_failure():
    step = consumer()
    other = replace(step, bind=[replace(step.bind[0], from_step="private source")])
    binding.resolve_bindings(other, {})


@pytest.mark.parametrize("projection", ["backend", "e2e"])
@pytest.mark.parametrize("site", [
    "ordinary", "nested", "__iter__", "__contains__", "__getitem__", "validation", "copy",
])
def test_late_normalized_response_fault_cannot_choose_blocked(tmp_path, projection, site):
    import yaml

    from refracto import ports
    from refracto.runner import run_scenario
    from tests.test_object_state_runtime import adapters

    # The second response expires access to the first. The exception arises
    # during preparation of the third step, outside the normalize callback.
    class Normalizer:
        expired = False

        def normalize(self, response):
            if response.request.path == "create":
                return ExpiringResponse(True, {"id": 22}, 200, response)
            self.expired = True
            return ports.NormalizedResponse(True, {}, 200, response)

    class PayloadType(type):
        def __eq__(cls, other):
            if site == "validation":
                _nested_failure()
            return other is str

        __hash__ = type.__hash__

    class Payload(metaclass=PayloadType):
        def __deepcopy__(self, memo):
            raise binding.InvalidDependency._from_core("private message", ["private source"])

    class ExpiringResponse(ports.NormalizedResponse):
        def __getattribute__(self, name):
            if name == "fields" and normalizer.expired:
                if site == "ordinary":
                    raise binding.InvalidDependency("private message", ["private source"])
                if site == "nested":
                    _nested_failure()
                if site in ("validation", "copy"):
                    return {"id": Payload()}
                return type("Fields", (dict,), {site: lambda *args: _nested_failure()})(id=22)
            return super().__getattribute__(name)

    normalizer = Normalizer()
    path = tmp_path / "records.yaml"
    path.write_text(yaml.safe_dump(document([
        request("create"), request("expire"),
        request("read", ["records", {"from_step": "create", "response_field": "id"}]),
        request("later"),
    ])), encoding="utf-8")
    bundle = adapters(normalizer=normalizer)
    report = run_scenario(path, bundle, projections=(projection,))
    steps = report.domains[0].steps
    assert [s.status for s in steps] == ["PASSED", "PASSED", "ERROR", "BLOCKED"]
    assert steps[2].detail.startswith("Response binding failed")
    assert "private" not in steps[2].detail and not steps[2].blocked_by
    assert steps[3].blocked_by == ["read"]
    assert len(bundle.api.sent) == 2
