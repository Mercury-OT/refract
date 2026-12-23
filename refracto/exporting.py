"""Provisional, positive-list exports from one loaded Scenario or Flow.

This module never serializes a dataclass generically. Declaration inspection
and local scalar disclosure have separate, purpose-specific projections.
"""
from dataclasses import dataclass, field, fields

from refracto.declaration.loader import load_flow, load_scenario
from refracto.declaration.model import Flow, Scenario
from refracto.declaration.run_values import _parse_run_time
from refracto.disclosure import ExportFields, LocalData
from refracto.errors import _permitted
from refracto.export_plan import _symbolic
from refracto.report import BLOCKED, ERROR, SKIPPED, FlowReport
from refracto.runner import (Adapters, PollConfig, _run_loaded_flow,
                             _run_loaded_scenario, _VALID_PROJECTIONS)


@dataclass(frozen=True)
class ExecutionHost:
    """A trusted operator's configuration. No default profile can be set here."""
    adapters: Adapters = field(repr=False)
    mock_plan: object = field(default=None, kw_only=True, repr=False)
    fields: ExportFields = field(default_factory=ExportFields, kw_only=True, repr=False)

    def __post_init__(self):
        if not isinstance(self.adapters, Adapters) or type(self.fields) is not ExportFields:
            raise ValueError("invalid execution host")


def _public(record, *names):
    """An explicit selection never overrides a sensitive marker."""
    definitions = {item.name: item for item in fields(record)}
    if any(definitions[name].metadata.get("sensitive") for name in names):
        raise ValueError("sensitive field excluded from public metadata")
    return {name: getattr(record, name) for name in names}


def _locations(items):
    return [_public(item, "step_id", "point", "index", "check") for item in items]


def _check(result):
    record = _public(result, "point", "check", "ok", "step", "attempt_index", "declarations")
    record["declarations"] = _locations(record["declarations"])
    return record


_NOT_CHECKED = {
    "backend_state is outside frontend mock scope": "state_outside_frontend",
    "UI checks are outside backend projection": "ui_outside_backend",
    "UI actions/checks are outside backend projection": "ui_outside_backend",
    "UI action/checks are outside backend projection": "ui_outside_backend",
    "object_id selection is outside backend projection": "selection_outside_backend",
    "mock fixtures are not live backend evidence": "mock_evidence_only",
    "background diagnostics truncated": "background_truncated",
    "background HTTP acquisition failed": "background_http_unavailable",
    "background request body not represented": "background_body_not_represented",
}


def _scope(note):
    if type(note) is str:
        if note.endswith(" is outside contract scope"):
            return "outside_contract"
        if note.endswith("backend-state not evaluated: poll has no successful terminal response"):
            return "no_successful_poll_response"
        return _NOT_CHECKED.get(note, "reason_withheld")
    return "reason_withheld"


def _skip(status, origin, reason):
    # An adapter's skip text has no authority to identify a missing core probe.
    if status == SKIPPED:
        if origin is not None and _public(origin, "timed_out")["timed_out"]:
            return "poll_timeout_skip"
        return "action_skipped"
    if type(reason) is str:
        if reason.endswith("no StateProbe (backend-state evidence unavailable)") or (
                reason == "declared backend_state unavailable: no StateProbe"):
            return "state_probe_unavailable"
        if reason.endswith("no ObjectStateProbe (object-state evidence unavailable)"):
            return "object_probe_unavailable"
    return "reason_withheld"


def _step(step, local):
    result = _public(step, "step_id", "status", "user", "session_generation", "attempts")
    links = _public(step, "blocked_by", "after_failures", "declared_checks", "checks",
                    "skipped", "not_checked", "response_origin", "object_poll")
    result.update(blocked_by=list(links["blocked_by"]), after_failures=list(links["after_failures"]),
                  declared_checks=_locations(links["declared_checks"]),
                  checks=[_check(item) for item in links["checks"]],
                  skipped=[_skip(step.status, links["response_origin"], item) for item in links["skipped"]],
                  not_checked=[_scope(item) for item in links["not_checked"]])
    if step.status == ERROR:
        detail = _public(step, "detail")["detail"]
        result["reason"] = detail if _permitted(detail) else "execution_error"
    elif step.status == BLOCKED:
        result["reason"] = "blocked_by_prior_step_or_dependency"
    if links["object_poll"] is not None:
        result["object_poll"] = _public(links["object_poll"], "outcome", "attempts")
    if local is not None:
        data = local.step(step)
        if data:
            result["local"] = data
    return result


def _domain(domain, local):
    data = _public(domain, "projection", "steps", "skipped", "not_checked", "flow_after_failures")
    return {"projection": data["projection"], "status": domain.status,
            "flow_after_failures": list(data["flow_after_failures"]),
            "steps": [_step(item, local) for item in data["steps"]],
            "skipped": ["reason_withheld" for _ in data["skipped"]],
            "not_checked": [_scope(item) for item in data["not_checked"]]}


def _scenario(report, local):
    data = _public(report, "scenario_id", "selected", "domains")
    return {"scenario_id": data["scenario_id"], "selected": data["selected"],
            "status": report.status, "domains": [_domain(d, local) for d in data["domains"]]}


def _report(report, local):
    if isinstance(report, FlowReport):
        data = _public(report, "flow_id", "scenarios")
        return {"flow_id": data["flow_id"], "status": report.status,
                "scenarios": [{**_public(node, "node_id"), **_scenario(node, local)}
                              for node in data["scenarios"]]}
    return _scenario(report, local)


def _declaration_document(plan):
    """A symbolic source snapshot has no execution verdict."""
    if type(plan) not in (Flow, Scenario):
        raise TypeError("expected a loaded Scenario or Flow")
    return {"export_version": 1, "kind": "flow" if isinstance(plan, Flow) else "scenario",
            "profile": "default", "declaration": _symbolic(plan)}


def _run_document(plan, host, *, projections, run_time=None, full_local=False):
    """Execute the loaded plan once and emit only classified information."""
    selected = tuple(projections)
    if (not selected or len(set(selected)) != len(selected)
            or set(selected) - _VALID_PROJECTIONS
            or ("contract" in selected and "backend" not in selected)):
        raise ValueError("invalid explicit projection selection")
    _parse_run_time(run_time)
    if type(full_local) is not bool:
        raise TypeError("explicit local profile selection required")
    if isinstance(host, Adapters):
        host = ExecutionHost(host)
    if type(host) is not ExecutionHost:
        raise TypeError("expected an execution host")
    document = _declaration_document(plan)
    local = LocalData(plan, host.fields) if full_local else None
    classified = {}

    def capture(executions):
        classified.update(local.parameters(executions))

    execute = _run_loaded_flow if isinstance(plan, Flow) else _run_loaded_scenario
    report = execute(plan, host.adapters, projections=selected, poll_config=PollConfig(),
                     mock_plan=host.mock_plan, run_time=run_time,
                     capture=capture if full_local else None)
    document["report"] = _report(report, local)
    if full_local:
        document["profile"] = "full-local"
        document["warning"] = "Contains real data. Local use only. Do not share."
        document["report"]["local_parameters"] = classified
    return document


def _load(path, flow):
    if type(flow) is not bool:
        raise TypeError("explicit declaration kind required")
    return load_flow(path) if flow else load_scenario(path)


def declaration_document(path, *, flow=False):
    """Use the source directly. A caller-mutated plan cannot retain its old digest."""
    return _declaration_document(_load(path, flow))


def run_document(path, host, *, projections, flow=False, run_time=None, full_local=False):
    """Read once and bind separate execution copies of this exact source."""
    return _run_document(_load(path, flow), host, projections=projections,
                         run_time=run_time, full_local=full_local)
