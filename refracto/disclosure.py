"""Exact, host-classified scalar disclosures for an explicitly local export.

The only sensitive containers read here are the ones required for these
individual selections. Neither the header exclusion nor the positive policy
tries to recognize credentials by inspecting arbitrary strings.
"""
from collections import defaultdict
from dataclasses import dataclass

from refracto.declaration.collections import is_scalar
from refracto.declaration.model import Flow, ResultSource, RunTime, StringConcat, ValueRef
from refracto.report import ScalarDifference


@dataclass(frozen=True, kw_only=True, slots=True)
class ExportFields:
    """Trusted host classifications. This object never enables local output."""
    parameters: frozenset[str] = frozenset()
    responses: frozenset[tuple[str, str]] = frozenset()
    objects: frozenset[tuple[str, str, str]] = frozenset()

    def __post_init__(self):
        for entries, size in ((self.parameters, 1), (self.responses, 2), (self.objects, 3)):
            if type(entries) is not frozenset:
                raise TypeError("export classifications must be frozen sets")
            for item in entries:
                keys = (item,) if size == 1 else item
                if (type(keys) is not tuple or len(keys) != size
                        or any(type(key) is not str or not key.strip() or "*" in key for key in keys)):
                    raise ValueError("export classifications require exact field names")


def _sources(node, bindings):
    """Follow parsed references only, never keys in a literal object."""
    if isinstance(node, ValueRef):
        if node.source == "bind":
            ref = bindings[node.key]
            yield ("response", ref.from_step, ref.field)
            yield from _sources(ref.matching, bindings)
        else:
            yield (node.source, node.key)
    elif isinstance(node, ResultSource):
        yield ("response", node.from_step, node.response_field)
    elif isinstance(node, RunTime):
        yield ("clock",)
    elif isinstance(node, StringConcat):
        for part in node.parts:
            yield from _sources(part, bindings)
    elif type(node) in (list, dict):
        for value in node.values() if type(node) is dict else node:
            yield from _sources(value, bindings)


def _closure(sources, edges):
    found = set(sources)
    pending = list(found)
    while pending:
        for source in edges.get(pending.pop(), ()):
            if source not in found:
                found.add(source)
                pending.append(source)
    return found


def _protected(plan, scenario, allowed_parameters):
    """Block header ancestors and anything derived from those ancestors.

    A Flow key can change writers. Include every candidate writer, even if
    a particular projection stopped before one of the reads or writes.
    """
    bindings = dict(scenario.reference_bindings)
    bindings.update((item.placeholder, item) for step in scenario.steps for item in step.bind)
    parents = defaultdict(set)
    headers = set()
    for step in scenario.steps:
        if step.request is not None:
            headers.update(_sources(step.request.headers, bindings))
    for name, value in scenario.parameters.items():
        parents["input", name].update(_sources(value, bindings))
    if isinstance(plan, Flow):
        for node in plan.nodes:
            for name, source in node.write_flow.items():
                parents["flow", name].update(_sources(source, bindings))

    protected = _closure(headers, parents)
    # Parameter aliases also require explicit permission for every input.
    # Flow slots and response selectors are never authorized as parameters.
    children = defaultdict(set)
    hidden = set(protected)
    for target, sources in parents.items():
        for source in sources:
            children[source].add(target)
            if source != ("clock",) and (source[0] != "input" or source[1] not in allowed_parameters):
                hidden.add(source)
    return protected, _closure(hidden, children)


class LocalData:
    """Derive eligibility from the unbound declaration before executing it."""

    def __init__(self, plan, fields: ExportFields):
        if type(fields) is not ExportFields:
            raise TypeError("local disclosure requires ExportFields")
        scenario = plan.scenario if isinstance(plan, Flow) else plan
        self._steps = {step.id: step for step in scenario.steps}
        # Compiled parameter positions can change when a child merely reorders
        # keys. Neither those positions nor escaped collisions are stable grants.
        approved = frozenset(key for key in fields.parameters
                             if not isinstance(plan, Flow) and not key.startswith("@"))
        protected, hidden = _protected(plan, scenario, approved)
        self._parameters = {key for key in approved.intersection(scenario.parameters)
                            if ("input", key) not in hidden}
        self._responses = {source for source in fields.responses if ("response", *source) not in protected}
        self._objects = fields.objects

    def parameters(self, executions):
        """Take approved scalar snapshots from the actual projection copies."""
        result = {}
        for projection, execution in executions.items():
            values = {item.kind: item.value for item in execution.inputs
                      if item.kind in self._parameters and is_scalar(item.value)}
            if values:
                result[projection] = values
        return result

    def step(self, result):
        declaration = self._steps.get(result.step_id)
        if declaration is None:
            return {}
        data = {
            "bindings": list(self._bindings(declaration, result)),
            "differences": list(self._differences(declaration, result)),
            "observations": list(self._observations(declaration, result)),
        }
        return {key: values for key, values in data.items() if values}

    def _bindings(self, declaration, result):
        for ref in declaration.bind:
            source = (ref.from_step, ref.field)
            if (source not in self._responses or ref.key is not None
                    or ref.matching is not None or ref.member_field is not None):
                continue
            origin = result.binding_sources.get(ref.placeholder)
            if (origin is None or (origin.origin.step_id, origin.response_field) != source
                    or ref.placeholder not in result.resolved_bindings):
                continue
            value = result.resolved_bindings[ref.placeholder]
            if is_scalar(value):
                yield {"from_step": ref.from_step, "response_field": ref.field, "value": value}

    def _differences(self, declaration, result):
        for index, check in enumerate(result.checks):
            difference = check.scalar_difference
            if (type(difference) is not ScalarDifference or check.ok is not False
                    or check.point != "response" or check.check != "field_equals"
                    or len(check.declarations) != 1 or not is_scalar(difference.value)
                    or (result.step_id, difference.field) not in self._responses):
                continue
            position, = check.declarations
            if (position.step_id != result.step_id or position.point != "response"
                    or position.check != "field_equals"
                    or not 0 <= position.index < len(declaration.expect.response)):
                continue
            assertion = declaration.expect.response[position.index]
            if assertion.check != "field_equals" or assertion.params["field"] != difference.field:
                continue
            item = {"check_index": index, "field": difference.field, "present": difference.present}
            if difference.present:
                item["value"] = difference.value
            yield item

    def _observations(self, declaration, result):
        approved = {(a.params["object"], a.params["field"]) for a in declaration.expect.backend_state
                    if a.check == "object_field_equals"
                    and (result.step_id, a.params["object"], a.params["field"]) in self._objects}
        for index, snapshot in enumerate(result.state_observations):
            query = snapshot.query
            fields = [name for name in query.fields if (query.object, name) in approved]
            if not fields or query.step_id != result.step_id:
                continue
            count = len(snapshot.objects)
            found = snapshot.objects[0].fields if snapshot.complete and count == 1 else {}
            yield {"observation_index": index, "object": query.object,
                   "complete": snapshot.complete, "match_count": count,
                   "fields": {name: found[name] for name in fields if name in found and is_scalar(found[name])}}
