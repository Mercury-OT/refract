"""The local profile releases only classified scalars with traceable sources."""
from dataclasses import FrozenInstanceError
import json

import pytest

from refracto import ports
from refracto.declaration.loader import load_flow, load_scenario
from refracto.declaration.run_values import bind_projection_values
from refracto.disclosure import ExportFields, LocalData
from refracto.runner import run_flow, run_scenario
from tests.fakes import FakeApi
from tests.test_flow_runtime import adapters, field, flow_path, request, scenario
from tests.test_object_state_runtime import Probe, api_step, check, write
from tests.test_scenario_include import include, leaf, parent, write_bundle


SECRET = "synthetic-withheld"


def response(**fields):
    return {"json": {"success": True, "data": fields}}


def source(name, **selection):
    return {"from_step": "create", "response_field": name, **selection}


def read(tmp_path, raw, data):
    path = tmp_path / "declaration.yaml"
    path.write_text(json.dumps(raw))
    bundle = adapters({("POST", "create"): response(**data)})
    report = run_scenario(path, bundle, projections=("backend",))
    return load_scenario(path), report.domains[0].steps


@pytest.mark.parametrize("key, entries", [
    ("parameters", ["name"]), ("parameters", {"name"}), ("parameters", frozenset(["*"])),
    ("parameters", frozenset([False])), ("responses", frozenset(["id"])),
    ("responses", frozenset([("create", " ")])), ("responses", frozenset([("*", "id")])),
    ("objects", frozenset([("read", "id")])), ("objects", frozenset([("read", "item", 1)])),
])
def test_configuration_must_use_immutable_exact_names(key, entries):
    with pytest.raises((ValueError, TypeError)):
        ExportFields(**{key: entries})


def test_no_configuration_cannot_release_even_valid_data(tmp_path):
    document = scenario("example", [request("create"), request("use", body={"id": source("id")})],
                        parameters={"value": SECRET})
    plan, steps = read(tmp_path, document, {"id": SECRET})
    assert steps[1].resolved_bindings
    policy = ExportFields()
    with pytest.raises(FrozenInstanceError):
        policy.parameters = frozenset({"value"})
    local = LocalData(plan, policy)
    assert not local.step(steps[1])
    assert SECRET not in json.dumps(local.parameters(bind_projection_values(plan, ("backend",))))


@pytest.mark.parametrize("value", [False, 0, "", 2.5])
def test_release_only_classified_response_scalar_at_exact_source(tmp_path, value):
    data = {"id": value, "record": {"private": SECRET},
            "items": [{"code": "one", "private": SECRET}], "other": SECRET}
    document = scenario("example", [request("create"), request("use", body={
        "id": source("id"), "complete": source("record"), "item": source("record", key="private"),
        "member": source("items", matching={"code": "one"}, member_field="private"),
        "other": source("other")})])
    plan, steps = read(tmp_path, document, data)
    assert len(steps[1].resolved_bindings) == 5
    fields = ExportFields(responses=frozenset({
        ("create", "id"), ("create", "record"), ("create", "items"), ("use", "other")}))
    local = LocalData(plan, fields)
    result = local.step(steps[1])
    assert result == {"bindings": [{"from_step": "create", "response_field": "id", "value": value}]}
    assert type(result["bindings"][0]["value"]) is type(value)
    steps[1].binding_sources.clear()
    assert not local.step(steps[1])


@pytest.mark.parametrize("data,present", [({}, False), ({"id": None}, True), ({"id": False}, True),
                                            ({"id": 0}, True), ({"id": ""}, True)])
def test_only_real_failed_scalar_comparison_can_report_observed_or_missing(tmp_path, data, present):
    plan, steps = read(tmp_path, scenario("example", [request("create", response=[
        field("id", "other"), field("another", "no"), field("object", {"example": 0})])]),
        {**data, "another": SECRET, "object": {"extra": SECRET}})
    fields = ExportFields(responses=frozenset({("create", "id"), ("create", "object")}))
    result = LocalData(plan, fields).step(steps[0])
    assert result == {"differences": [{"check_index": 0, "field": "id", "present": present,
                                       **({"value": data["id"]} if present else {})}]}
    if present:
        assert type(result["differences"][0]["value"]) is type(data["id"])


@pytest.mark.parametrize("matches, complete", [(0, True), (1, True), (1, False), (2, True)])
def test_object_identity_and_unclassified_observations_remain_hidden(tmp_path, matches, complete):
    path = write(tmp_path, [api_step(checks=[check(), check("other", "unset")])])

    def facts(query):
        found = ports.ObservedObject(id=query.id, fields={"name": "observed", "other": SECRET})
        return ports.ObjectStateFacts(query=query, source=SECRET, complete=complete, objects=[found] * matches)

    bundle = adapters()
    bundle.object_state = Probe(facts)
    step = run_scenario(path, bundle, projections=("backend",)).domains[0].steps[0]
    fields = ExportFields(objects=frozenset({
        ("read", "record", "name"), ("elsewhere", "record", "other"), ("read", "table", "other")}))
    plan = load_scenario(path)
    assert LocalData(plan, fields).step(step) == {"observations": [
        {"object": "record", "observation_index": 0, "complete": complete, "match_count": matches,
         "fields": {"name": "observed"} if complete and matches == 1 else {}}]}
    assert not LocalData(plan, ExportFields()).step(step)


def test_header_input_blocks_both_alias_directions_and_direct_response(tmp_path):
    headers = {"If-Match": {"concat": ["v-", source("marker"), {"from_parameter": "alias"}]}}
    consume = request("consume", body={"v": source("marker")})
    consume["do"]["request"]["headers"] = headers
    plan, steps = read(tmp_path, scenario("example", [request("create"), consume],
        parameters={"name": SECRET, "alias": {"concat": ["alias-", {"from_parameter": "name"}]},
                    "other": {"concat": ["other-", {"from_parameter": "name"}]},
                    "safe": "safe-value"}), {"marker": SECRET})
    assert steps[1].resolved_bindings
    policy = ExportFields(parameters=frozenset(plan.parameters), responses=frozenset({("create", "marker")}))
    local = LocalData(plan, policy)
    assert local.step(steps[1]) == {}
    assert local.parameters(bind_projection_values(plan, ("backend",))) == {"backend": {"safe": "safe-value"}}


def test_parameter_classification_cannot_authorize_dependencies_implicitly(tmp_path):
    document = scenario("example", [request("create")], parameters={
        "id": {"from_run": "unique"}, "private": SECRET, "object": {"marker": SECRET},
        "alias": {"concat": ["item-", {"from_parameter": "private"}]}, "empty": None})
    plan, _ = read(tmp_path, document, {})
    policy = ExportFields(parameters=frozenset({"id", "object", "alias", "empty"}))
    local = LocalData(plan, policy)
    executions = bind_projection_values(plan, ("backend", "contract", "e2e"))
    released = local.parameters(executions)
    assert released == {name: {"id": execution.parameters["id"], "empty": None}
                        for name, execution in executions.items()}
    assert released["backend"] == released["contract"] != released["e2e"]


def test_header_reached_via_included_parameter_hides_original_and_alias(tmp_path):
    child = leaf()
    child["steps"][0]["do"]["request"]["headers"] = {"If-Match": {"from_parameter": "name"}}
    root = parent([include(**{"with": {"name": {"from_parameter": "alias"}}})],
                  parameters={"alias": SECRET})
    plan = load_scenario(write_bundle(tmp_path, root, child)[0])
    local = LocalData(plan, ExportFields(parameters=frozenset(plan.parameters)))
    assert SECRET not in json.dumps(local.parameters(bind_projection_values(plan, ("backend",))))


def test_flow_copies_do_not_reauthorize_a_header_source(tmp_path):
    consume = request("consume")
    consume["do"]["request"]["headers"] = {"If-Match": {"from_flow": "copy"}}
    path = flow_path(tmp_path, [
        scenario("first", [request("create"), request("repeat", body={"token": source("private")})],
                 writes={"slot": source("private")}),
        scenario("second", [request("copy")], writes={"copy": {"from_flow": "slot"}}),
        scenario("third", [consume]),
    ], parameters={"slot": {}, "copy": {}})
    plan = load_flow(path)
    bundle = adapters({("POST", "create"): response(private=SECRET)})
    report = run_flow(path, bundle, projections=("backend",))
    result = report.scenarios[0].domains[0].steps[1]
    assert result.resolved_bindings and bundle.api.sent[-1].headers == {"If-Match": SECRET}
    policy = ExportFields(responses=frozenset({("n0/create", "private")}),
                          parameters=frozenset(plan.scenario.parameters))
    local = LocalData(plan, policy)
    assert local.step(result) == {}


def test_repeated_child_mappings_are_qualified_even_through_named_results(tmp_path):
    child = leaf()
    child["results"] = {"identity": source("id")}
    first = {"from_step": "left", "result": "identity"}
    second = {"from_step": "right", "result": "identity"}
    use = request("use", body={"one": first, "two": second})
    use["do"]["request"]["headers"] = {"If-Match": dict(first)}
    path, _ = write_bundle(tmp_path, parent([include("left"), include("right"), use]), child)
    plan = load_scenario(path)
    class FirstPrivate(FakeApi):
        def send(self, spec, session):
            self.responses["POST", "records"] = response(id="classified" if self.sent else SECRET)
            return super().send(spec, session)

    bundle = adapters(api=FirstPrivate())
    report = run_scenario(path, bundle, projections=("backend",))
    result = report.domains[0].steps[-1]
    assert len(result.resolved_bindings) == 2
    for name in ("create", "left/create"):
        local = LocalData(plan, ExportFields(responses=frozenset({(name, "id")})))
        assert not local.step(result)
    local = LocalData(plan, ExportFields(responses=frozenset({("right/create", "id")})))
    assert local.step(result) == {
        "bindings": [{"from_step": "right/create", "response_field": "id", "value": "classified"}]}


def test_mismatch_on_a_field_later_bound_into_header_is_also_hidden(tmp_path):
    use = request("use")
    use["do"]["request"]["headers"] = {"If-Match": source("id")}
    plan, steps = read(tmp_path, scenario("example", [
        request("create", response=[field("id", "other")]), use]), {"id": SECRET})
    assert steps[0].checks[0].scalar_difference.value == SECRET
    local = LocalData(plan, ExportFields(responses=frozenset({("create", "id")})))
    assert not any(local.step(item) for item in steps)


def test_nested_unclassified_observed_fields_are_not_implicitly_disclosed(tmp_path):
    path = write(tmp_path, [api_step()])

    def facts(query):
        obj = ports.ObservedObject(id=query.id, fields={"name": {"value": SECRET}})
        return ports.ObjectStateFacts(query=query, source=SECRET, complete=True, objects=[obj])

    bundle = adapters()
    bundle.object_state = Probe(facts)
    step = run_scenario(path, bundle, projections=("backend",)).domains[0].steps[0]
    policy = ExportFields(objects=frozenset({("read", "record", "name")}))
    result = LocalData(load_scenario(path), policy).step(step)
    assert result["observations"][0]["match_count"] == 1
    assert result["observations"][0]["fields"] == {}
    assert SECRET not in json.dumps(result)


def test_clock_derived_from_same_base_as_header_is_withheld(tmp_path):
    send = request("send")
    send["do"]["request"]["headers"] = {"If-Match": {"from_parameter": "now"}}
    plan, _ = read(tmp_path, scenario("example", [send], parameters={
        "now": {"from_run": "time"}, "copy": {"from_run": "time"}, "counter": 0}), {})
    local = LocalData(plan, ExportFields(parameters=frozenset(plan.parameters)))
    assert local.parameters(bind_projection_values(plan, ("backend",))) == {"backend": {"counter": 0}}
