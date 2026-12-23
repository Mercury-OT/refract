"""Allowlisted symbolic declarations from the unbound, validated loader output.

Source-level expectations and logical paths require the same audience as
their source. No runner, clock, adapter, filesystem or bound data is needed.
"""
from refracto.declaration import model, vocabulary
from refracto.declaration.expansion import value_renderer
from refracto.inventory import declared
from refracto.report import DeclaredCheck


# Unexpected additions cannot widen this projection. Containers already marked
# sensitive (path segments, checks, input values and file descriptors) get
# dedicated projections below, never a generic conversion of their contents.
_STRUCTURE = {
    model.Scenario: "id users source_sha256 source_lookup include_dependencies steps inputs parameter_origins "
                    "results included_results include_user_mappings reference_bindings",
    model.Flow: "id users parameters nodes on_failure source_pins scenario",
    model.FlowNode: "id scenario_id step_ids with_users read_inputs write_flow",
    model.FlowParameter: "initialized",
    model.Input: "kind",
    model.Step: "id action user session on_failure target key duration request request_asserted "
                "expect poll object_poll bind value",
    model.PollPolicy: "on_timeout",
    model.Expect: "frontend response backend_state",
    model.Assertion: "check",
    model.RequestTemplate: "method",
    model.Binding: "placeholder field from_step key member_field",
    model.ResultSource: "from_step response_field",
    model.ValueRef: "source key",
    model.RunTime: "unit amount",
    DeclaredCheck: "step_id point index check",
}
_PARAMETER_KEYS = ("name", "scenario_id", "include_step_id", "flow_node_id")
_SOURCE_KEYS = ("scenario_id", "step_id", "include_step_id", "sha256", "source_user",
                "effective_user", "flow_node_id", "scheduled_scenario_id")
_EXPECT_KEYS = frozenset({"anchor", "count", "id", "field", "value", "values", "op",
                          "header", "matching", "object", "span", "attr"})


def _pins(entries):
    return {name: {"sha256": entry["sha256"]} for name, entry in entries.items()}


def _result(source):
    return {"from_step": source.from_step, "response_field": source.response_field}


def _write(source):
    if isinstance(source, model.ResultSource):
        return _result(source)
    return {"from_flow" if source.source == "flow" else "from_parameter": source.key}


def _scenario(scenario):
    show = value_renderer(scenario)
    hide = value_renderer(scenario, literals=False)
    header_names = {name.lower() for step in scenario.steps if step.request is not None
                    for name in (step.request.headers or {})}

    def request(template):
        data = {"method": template.method, "path": [show(item) for item in template.path_segments]}
        if template.body is not None:
            data["body"] = hide(template.body)
        if template.query is not None:
            data["query"] = hide(template.query)
        if template.headers is not None:
            data["headers_declared"] = bool(template.headers)
        if template.file_descriptors is not None:
            data["files"] = [{"sha256": asset["sha256"]} for asset in template.file_descriptors.values()]
        return data

    def expectation(point, assertion):
        keys = vocabulary.required_params(point, assertion.check)
        render = hide if ("header" in keys and assertion.params["header"].lower() in header_names) else show
        return {"check": assertion.check,
                **{k: render(assertion.params[k]) for k in keys if k in _EXPECT_KEYS}}

    def leaf(step):
        source = scenario.source_lookup[step.id]
        data = {"id": step.id, "source": {k: source[k] for k in _SOURCE_KEYS if k in source},
                "user": scenario.selected_user(step) or "anonymous", "session": step.session or "reuse",
                "on_failure": step.on_failure,
                "do": {"request": request(step.request)} if step.action == "request" else step.action}
        for name in ("target", "key", "duration"):
            if getattr(step, name) is not None:
                data[name] = getattr(step, name)
        if step.action == "fill":
            data["value"] = hide(step.value)
        if step.object_id is not None:
            data["object_id"] = show(step.object_id)
        if step.file_descriptor is not None:
            data["file"] = {"sha256": step.file_descriptor["sha256"]}
        for name in ("poll", "object_poll"):
            policy = getattr(step, name)
            if policy is not None:
                data[name] = {"on_timeout": policy.on_timeout}
        expect = {}
        if step.request_asserted:
            expect["request"] = request(step.request)
        for point, label in (("frontend", "ui"), ("response", "response"), ("backend_state", "backend_state")):
            assertions = getattr(step.expect, point)
            if assertions:
                expect[label] = [expectation(point, item) for item in assertions]
        if expect:
            data["expect"] = expect
        # The union includes transport checks that have a separate location
        # only when a UI request is exercised through the backend projection.
        locations = dict.fromkeys(declared(step, "e2e") + declared(step, "backend"))
        data["declared_checks"] = [
            {"step_id": loc.step_id, "point": loc.point, "index": loc.index, "check": loc.check}
            for loc in sorted(locations, key=lambda item: vocabulary.OBSERVATION_POINTS.index(item.point))
        ]
        return data

    return {
        "schema_version": 1, "scenario": scenario.id, "users": list(scenario.users),
        "parameters": {name: hide(item) for name, item in scenario.parameters.items()},
        "parameter_origins": {slot: {k: origin[k] for k in _PARAMETER_KEYS if k in origin}
                              for slot, origin in scenario.parameter_origins.items()},
        "dependencies": _pins(scenario.include_dependencies),
        "include_user_mappings": {name: dict(mapping) for name, mapping in scenario.include_user_mappings.items()},
        "results": {key: _result(source) for key, source in scenario.results.items()},
        "included_results": {name: {key: _result(source) for key, source in items.items()}
                             for name, items in scenario.included_results.items()},
        "steps": [leaf(step) for step in scenario.steps],
    }


def _symbolic(plan):
    """Preserve loader identity and symbolic sources, independently of execution."""
    for record, names in _STRUCTURE.items():
        if any(record.__dataclass_fields__[name].metadata.get("sensitive") for name in names.split()):
            raise ValueError("declaration export field requires sensitivity review")
    if type(plan) is model.Scenario and plan.source_sha256 is not None:
        return {"sha256": plan.source_sha256, **_scenario(plan)}
    if type(plan) is not model.Flow or not plan.source_pins:
        raise ValueError("a loaded Scenario or Flow is required")
    pins = plan.source_pins
    dependencies = {}
    for name, entry in pins["scenarios"].items():
        dependency = {"sha256": entry["sha256"], "includes": _pins(entry["includes"])}
        if "includes_sha256" in entry:
            dependency["includes_sha256"] = entry["includes_sha256"]
        dependencies[name] = dependency
    return {
        "schema_version": 1, "flow": plan.id, "users": list(plan.users), "on_failure": plan.on_failure,
        "sha256": pins["flow_sha256"], "manifest_sha256": pins["manifest_sha256"],
        "dependencies": dependencies,
        "parameters": {k: {"initialized": p.initialized} for k, p in plan.parameters.items()},
        "scenarios": [{"id": n.id, "scenario": n.scenario_id, "step_ids": list(n.step_ids),
                       "with_users": dict(n.with_users), "read_inputs": dict(n.read_inputs),
                       "write_flow": {name: _write(item) for name, item in n.write_flow.items()}}
                      for n in plan.nodes],
        "execution": _scenario(plan.scenario),
    }
