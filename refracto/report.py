"""Run-result models and status semantics.

This module makes execution outcomes explicit:

* nothing that did not run may read as a silent pass
* graceful degradation remains visible
* control-flow outcomes are modeled as first-class step results

Hierarchy:

RunReport -> DomainResult -> StepResult -> CheckResult
"""
from dataclasses import dataclass, field

PASSED = "PASSED"            # ran >=1 check, all ok, nothing skipped
FAILED = "FAILED"            # >=1 failing check
DEGRADED = "DEGRADED"        # no failures, but a declared point was skipped
EMPTY = "EMPTY"              # selected/ran but asserted nothing
NOT_SELECTED = "NOT_SELECTED"  # grid filtered this scenario out — it did not run
SKIPPED = "SKIPPED"          # a step did not run as a tolerated outcome
BLOCKED = "BLOCKED"          # unavailable dependency or a prior step stopped the flow
ERROR = "ERROR"              # a step raised/errored rather than failing a check
COMPLETED = "COMPLETED"      # action completed; no assertion was evaluated
NOT_APPLICABLE = "NOT_APPLICABLE"  # action outside the selected projection


@dataclass(frozen=True)
class DeclaredCheck:
    """One value-free obligation in an expanded step, indexed within its point."""
    step_id: str
    point: str
    index: int
    check: str


@dataclass(frozen=True)
class ScalarDifference:
    """Exact, sensitive observation retained only on scalar equality mismatch."""
    field: str
    present: bool
    value: object = field(repr=False, metadata={"sensitive": True})


@dataclass
class CheckResult:
    point: str
    check: str
    ok: bool
    detail: str = field(default="", repr=False)
    step: str = ""
    declarations: tuple[DeclaredCheck, ...] = field(default=(), kw_only=True, repr=False, compare=False)
    attempt_index: int | None = field(default=None, kw_only=True, repr=False, compare=False)
    scalar_difference: ScalarDifference | None = field(default=None, kw_only=True, repr=False,
                                                       compare=False, metadata={"sensitive": True})


@dataclass(frozen=True)
class ResponseOrigin:
    """Value-free identity of an actual response, not a readiness claim."""
    step_id: str
    attempt_index: int
    is_final: bool
    timed_out: bool = False
    user: str | None = field(default=None, kw_only=True)
    session_generation: int | None = field(default=None, kw_only=True)


@dataclass(frozen=True)
class BindingSource:
    response_field: str
    origin: ResponseOrigin


@dataclass
class ObjectPollResult:
    """Value-free timing of read-only observation, separate from HTTP attempts."""
    timeout: float
    interval: float
    attempts: int = 0
    elapsed: float = 0.0
    outcome: str = "error"


@dataclass
class StepResult:
    step_id: str
    status: str
    checks: list = field(default_factory=list)
    skipped: list = field(default_factory=list)
    attempts: int = 1
    trace_id: object = None
    detail: str = field(default="", repr=False)
    declared_checks: tuple[DeclaredCheck, ...] = field(default=(), kw_only=True, repr=False, compare=False)
    not_checked: list[str] = field(default_factory=list, kw_only=True)
    after_failures: list[str] = field(default_factory=list, kw_only=True, compare=False)
    blocked_by: list[str] = field(default_factory=list, kw_only=True, compare=False)
    response_origin: ResponseOrigin | None = field(default=None, kw_only=True, compare=False)
    binding_sources: dict[str, BindingSource] = field(default_factory=dict, kw_only=True, compare=False)
    object_selection: object = field(default=None, kw_only=True, repr=False,
                                     compare=False, metadata={"sensitive": True})
    key_press: object = field(default=None, kw_only=True, repr=False,
                              compare=False, metadata={"sensitive": True})
    hover: object = field(default=None, kw_only=True, repr=False,
                          compare=False, metadata={"sensitive": True})
    file_selection: object = field(default=None, kw_only=True, repr=False,
                                   compare=False, metadata={"sensitive": True})
    state_observations: list = field(default_factory=list, kw_only=True, repr=False,
                                    compare=False, metadata={"sensitive": True})
    object_poll: ObjectPollResult | None = field(default=None, kw_only=True, compare=False)
    user: str | None = field(default=None, kw_only=True)
    session_generation: int | None = field(default=None, kw_only=True)
    resolved_bindings: dict[str, object] = field(
        default_factory=dict,
        repr=False,
        compare=False,
        kw_only=True,
        metadata={"sensitive": True},
    )


@dataclass
class DomainResult:
    projection: str
    steps: list = field(default_factory=list)
    skipped: list = field(default_factory=list)
    not_checked: list[str] = field(default_factory=list, kw_only=True)
    mock_consumption: list[dict[str, str]] = field(default_factory=list, kw_only=True)
    flow_reads: dict = field(default_factory=dict, kw_only=True)
    flow_writes: dict = field(default_factory=dict, kw_only=True)
    flow_after_failures: list[str] = field(default_factory=list, kw_only=True)
    provider_recordings: list = field(
        default_factory=list,
        repr=False,
        metadata={"sensitive": True},
    )

    @property
    def checks(self):
        return [c for s in self.steps for c in s.checks]

    @property
    def status(self):
        sts = [s.status for s in self.steps]
        # A polling timeout may retain SKIPPED control flow alongside a real
        # request failure. Tolerating the timeout cannot erase that failure.
        if ERROR in sts or FAILED in sts or any(not check.ok for check in self.checks):
            return FAILED
        if SKIPPED in sts or BLOCKED in sts or any(s.skipped for s in self.steps) or self.skipped:
            return DEGRADED
        if any(s.checks for s in self.steps):
            return PASSED
        return EMPTY

    @property
    def passed(self):
        return self.status == PASSED


@dataclass
class RunReport:
    scenario_id: str
    domains: list = field(default_factory=list)
    selected: bool = True
    source_lookup: dict = field(default_factory=dict, kw_only=True, compare=False, repr=False)
    run_unique_values: dict[str, dict[str, str]] = field(
        default_factory=dict, kw_only=True, compare=False, repr=False,
        metadata={"sensitive": True})
    run_time: str | None = field(default=None, kw_only=True, compare=False,
                                 repr=False, metadata={"sensitive": True})
    run_time_source: str | None = field(default=None, kw_only=True, compare=False,
                                        repr=False, metadata={"sensitive": True})
    run_time_values: dict[str, str] = field(default_factory=dict, kw_only=True, compare=False,
                                           repr=False, metadata={"sensitive": True})

    @property
    def status(self):
        if not self.selected:
            return NOT_SELECTED
        if not self.domains:
            return EMPTY
        ds = [d.status for d in self.domains]
        if FAILED in ds:
            return FAILED
        if all(s == EMPTY for s in ds):
            return EMPTY
        if any(s in (EMPTY, DEGRADED) for s in ds):
            return DEGRADED
        return PASSED

    @property
    def passed(self):
        return self.status == PASSED

    def degradations(self):
        """Return ``(projection, step_id, reason)`` for skipped or blocked work.

        Domain-level reasons have no owning step and therefore use ``None`` as
        their step id.
        """
        out = []
        for domain in self.domains:
            out.extend(
                (domain.projection, None, reason)
                for reason in domain.skipped
            )
            for step in domain.steps:
                if step.status == BLOCKED:
                    out.append((domain.projection, step.step_id,
                                "step was blocked" + (": " + ", ".join(step.blocked_by) if step.blocked_by else "")))
                out.extend(
                    (domain.projection, step.step_id, reason)
                    for reason in step.skipped
                )
        return out

    def localize(self):
        out = []
        for d in self.domains:
            for c in d.checks:
                if not c.ok:
                    out.append((d.projection, c.step, c.point, c.check, c.detail))
        return out


@dataclass(frozen=True)
class FlowValueProvenance:
    """An available or invalidated shared version, without its actual value."""
    version: int
    available: bool
    writer_node: str | None = None
    source: str = "initial"
    source_name: str | None = None
    response_field: str | None = None
    response_origin: ResponseOrigin | None = None
    source_version: int | None = None


@dataclass(frozen=True)
class FlowValueSnapshot:
    """Diagnostic history only; unavailable versions never supply a read."""
    provenance: FlowValueProvenance
    value: object = field(default=None, repr=False, metadata={"sensitive": True})


@dataclass
class FlowScenarioReport(RunReport):
    node_id: str = field(default="", kw_only=True)


@dataclass
class FlowReport:
    """One logical Flow run, retaining Scenario/domain/step boundaries."""
    flow_id: str
    run_id: str
    scenarios: list[FlowScenarioReport] = field(default_factory=list)
    source_lookup: dict = field(default_factory=dict, kw_only=True, repr=False)
    source_pins: dict = field(default_factory=dict, kw_only=True)
    parameter_history: dict = field(default_factory=dict, kw_only=True, repr=False,
                                    metadata={"sensitive": True})
    run_unique_values: dict = field(default_factory=dict, kw_only=True, repr=False,
                                     metadata={"sensitive": True})
    run_time: str | None = field(default=None, kw_only=True, repr=False,
                                 metadata={"sensitive": True})
    run_time_source: str | None = field(default=None, kw_only=True)
    run_time_values: dict = field(default_factory=dict, kw_only=True, repr=False,
                                   metadata={"sensitive": True})

    @property
    def status(self):
        statuses = [scenario.status for scenario in self.scenarios]
        if FAILED in statuses:
            return FAILED
        if not statuses or all(status == EMPTY for status in statuses):
            return EMPTY
        if any(status != PASSED for status in statuses):
            return DEGRADED
        return PASSED

    @property
    def passed(self):
        return self.status == PASSED

    @property
    def domains(self):
        """Convenience aggregate; ``scenarios`` retains the execution hierarchy."""
        names = dict.fromkeys(domain.projection for scenario in self.scenarios
                              for domain in scenario.domains)
        return [DomainResult(name,
            steps=[step for scenario in self.scenarios for domain in scenario.domains
                   if domain.projection == name for step in domain.steps],
            skipped=[reason for scenario in self.scenarios for domain in scenario.domains
                     if domain.projection == name for reason in domain.skipped],
            not_checked=[reason for scenario in self.scenarios for domain in scenario.domains
                         if domain.projection == name for reason in domain.not_checked],
            mock_consumption=[item for scenario in self.scenarios for domain in scenario.domains
                              if domain.projection == name for item in domain.mock_consumption],
            provider_recordings=[record for scenario in self.scenarios for domain in scenario.domains
                                 if domain.projection == name for record in domain.provider_recordings])
                for name in names]

    def degradations(self):
        return [(scenario.node_id, *item) for scenario in self.scenarios
                for item in scenario.degradations()]

    def localize(self):
        return [(scenario.node_id, *item) for scenario in self.scenarios
                for item in scenario.localize()]
