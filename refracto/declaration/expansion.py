"""Explicit source-confidentiality review rendering, never runtime serialization."""
import copy

from refracto.declaration.model import ValueRef, RunUnique, RunTime, StringConcat


def value_renderer(scenario, *, literals=True):
    """Render typed references identically for source review and bounded export."""
    if scenario.run_values_bound:
        raise ValueError("expanded review requires a symbolic declaration, not a bound run")
    bindings = dict(scenario.reference_bindings)
    bindings.update({binding.placeholder: binding for step in scenario.steps for binding in step.bind})

    def value(node):
        if isinstance(node, RunUnique):
            return {"kind": "run-value", "from_run": "unique"}
        if isinstance(node, RunTime):
            result = {"kind": "run-value", "from_run": "time"}
            if node.unit is not None:
                result["offset"] = {node.unit: node.amount}
            return result
        if isinstance(node, StringConcat):
            return {"kind": "concat", "parts": [value(part) for part in node.parts]}
        if isinstance(node, ValueRef):
            if node.source == "flow":
                return {"kind": "reference", "from_flow": node.key}
            if node.source == "input":
                return {"kind": "reference", "from_parameter": node.key}
            binding = bindings.get(node.key)
            if binding is not None:
                result = {"kind": "reference", "from_step": binding.from_step, "response_field": binding.field}
                if binding.key is not None:
                    result["key"] = binding.key
                if binding.matching is not None:
                    result["matching"] = {key: value(item) for key, item in binding.matching.items()}
                    result["member_field"] = binding.member_field
                return result
            # An unused with parameter still belongs in the explicit view, but
            # has no consuming leaf's Binding. Keys use loader's length prefix.
            length, _, rest = node.key.partition(":")
            count = int(length)
            return {"kind": "reference", "from_step": rest[:count], "response_field": rest[count + 1:]}
        if not literals:
            if isinstance(node, (dict, list)):
                children = node.values() if isinstance(node, dict) else node
                references = [item for item in map(value, children) if item["kind"] != "withheld"]
                if references:
                    return {"kind": "withheld-container", "references": references}
            return {"kind": "withheld"}
        if isinstance(node, list):
            return {"kind": "list", "items": [value(item) for item in node]}
        if isinstance(node, dict):
            return {"kind": "object", "entries": {key: value(item) for key, item in node.items()}}
        return {"kind": "literal", "value": node}

    return value


def expansion_view(scenario):
    value = value_renderer(scenario)
    parameters = scenario.parameters

    def aliases(items):
        return {name: {"from_step": source.from_step, "response_field": source.response_field}
                for name, source in items.items()}

    def request(template):
        result = {"method": template.method, "path": [value(item) for item in template.path_segments]}
        if template.body is not None:
            result["body"] = value(template.body)
        if template.query is not None:
            result["query"] = value(template.query)
        if template.headers is not None:
            result["headers"] = value(template.headers)
        if template.file_descriptors is not None:
            result["files"] = copy.deepcopy(template.file_descriptors)
        return result

    steps = []
    for step in scenario.steps:
        item = {"id": step.id, "source": copy.deepcopy(scenario.source_lookup.get(step.id)),
                "user": scenario.selected_user(step) or "anonymous", "session": step.session or "reuse",
                "on_failure": step.on_failure,
                "do": {"request": request(step.request)} if step.action == "request" else step.action}
        if step.target is not None:
            item["target"] = step.target
        if step.file_descriptor is not None:
            item["file"] = copy.deepcopy(step.file_descriptor)
        if step.action == "press":
            item["key"] = step.key
        if step.object_id is not None:
            item["object_id"] = value(step.object_id)
        if step.action == "fill":
            item["value"] = value(step.value)
        if step.duration is not None:
            item["duration"] = step.duration
        expect = {}
        if step.request_asserted:
            expect["request"] = request(step.request)
        for point, label in (("frontend", "ui"), ("response", "response"), ("backend_state", "backend_state")):
            assertions = getattr(step.expect, point)
            if assertions:
                expect[label] = [{"check": assertion.check,
                                  **{key: value(item) for key, item in assertion.params.items()}}
                                 for assertion in assertions]
        if expect:
            item["expect"] = expect
        if step.poll is not None:
            item["poll"] = {"on_timeout": step.poll.on_timeout}
        if step.object_poll is not None:
            item["object_poll"] = {"on_timeout": step.object_poll.on_timeout}
        steps.append(item)
    return {"view": "expanded-review/1", "scenario": scenario.id,
            "users": list(scenario.users), "description": scenario.description,
            "grid": None if scenario.grid is None else {"level": scenario.grid.level, "module": scenario.grid.module},
            "dependencies": copy.deepcopy(scenario.include_dependencies),
            "include_user_mappings": copy.deepcopy(scenario.include_user_mappings),
            "results": aliases(scenario.results),
            "included_results": {sid: aliases(items) for sid, items in scenario.included_results.items()},
            "parameters": {key: value(item) for key, item in parameters.items()}, "steps": steps}


def flow_expansion_view(flow):
    """An explicit source-confidentiality view of boundaries and symbolic data."""
    from refracto.declaration.model import ResultSource

    def write(source):
        if isinstance(source, ResultSource):
            return {"from_step": source.from_step, "response_field": source.response_field}
        return {"from_flow" if source.source == "flow" else "from_parameter": source.key}

    return {"view": "flow-expanded-review/1", "flow": flow.id, "description": flow.description,
            "users": list(flow.users), "on_failure": flow.on_failure,
            "parameters": {key: {"initial": copy.deepcopy(value.initial)} if value.initialized else {}
                           for key, value in flow.parameters.items()},
            "dependencies": copy.deepcopy(flow.dependencies),
            "source_pins": copy.deepcopy(flow.source_pins),
            "scenarios": [{"id": node.id, "scenario": node.scenario_id,
                           "with_users": dict(node.with_users), "step_ids": list(node.step_ids),
                           "read_inputs": dict(node.read_inputs),
                           "write_flow": {key: write(source) for key, source in node.write_flow.items()}}
                          for node in flow.nodes],
            "execution": expansion_view(flow.scenario)}
