"""Project value-free obligations and associate retained checks without evaluating them."""
from collections import defaultdict

from refracto.declaration.object_state import CHECKS as OBJECT_CHECKS
from refracto.report import DeclaredCheck


def declared(step, projection: str) -> tuple[DeclaredCheck, ...]:
    """Index within the original point, independently of probe availability."""
    if projection == "frontend" and step.action == "request":
        return ()
    items = []

    def add(point):
        items.extend(DeclaredCheck(step.id, point, index, assertion.check)
                     for index, assertion in enumerate(getattr(step.expect, point)))

    if projection in ("frontend", "e2e"):
        add("frontend")
    if step.request is not None:
        if projection != "contract" and step.request_asserted:
            items.append(DeclaredCheck(step.id, "request", 0, "request"))
        api_path = projection == "backend" or (projection == "e2e" and step.action == "request")
        if api_path and step.request.headers:
            items.append(DeclaredCheck(step.id, "request", int(step.request_asserted), "headers"))
        add("response")
    # A requestless state declaration still explains a preflight error.
    if projection in ("backend", "e2e"):
        add("backend_state")
    return tuple(items)


def _ordered_links(result):
    # Groups of like checks are emitted in declaration order. Probe reads can
    # regroup objects, so those carry their own original indices at the source.
    positions, groups = defaultdict(list), defaultdict(list)
    for item in result.declared_checks:
        if item.point != "backend_state" or item.check not in OBJECT_CHECKS:
            positions[item.point, item.check].append(item)
    for check in result.checks:
        if check.step == result.step_id and not check.declarations:
            groups[check.point, check.check].append(check)
    for key, checks in groups.items():
        slots = positions[key]
        if key == ("request", "headers") and len(slots) == 1:
            for check in checks:
                check.declarations = (slots[0],)
        elif len(slots) == len(checks):
            for check, slot in zip(checks, slots):
                check.declarations = (slot,)


def attach(domain, scenario):
    """Annotate engine-owned leaves. Out-of-band errors cannot reuse their names."""
    pending = {step.id: step for step in scenario.steps}
    for result in domain.steps:
        step = pending.pop(result.step_id, None)
        if step is not None:
            result.declared_checks = declared(step, domain.projection)
            _ordered_links(result)
    return domain
