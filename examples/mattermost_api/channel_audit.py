"""Experimental local audit for the two non-polling live page pilots only."""

from refracto.exporting import _step
from refracto.inventory import declared
from refracto.report import COMPLETED, PASSED, DeclaredCheck


def native_steps(domain):
    """Use the default report's closed metadata and diagnostic selection."""
    return {step.step_id: _step(step, None) for step in domain.steps}


def _same_position(observed, expected):
    return (type(observed) is DeclaredCheck and type(observed.index) is int
            and observed == expected)


def checks_complete(plan, domain, names):
    """These two pilots produce one ordered result per projected declaration.

    This check is unsuitable for grouped contract diffs and repeated attempts.
    Compare lists directly so indexing by ID cannot hide duplicate steps.
    """
    if (domain.projection != "e2e" or tuple(s.id for s in plan.steps) != names
            or tuple(s.step_id for s in domain.steps) != names):
        return False
    for action, step in zip(plan.steps, domain.steps, strict=True):
        expected = declared(action, "e2e")
        if (step.status != (PASSED if expected else COMPLETED) or step.skipped
                or type(step.attempts) is not int or step.attempts != 1
                or len(step.declared_checks) != len(expected) or len(step.checks) != len(expected)):
            return False
        for slot, retained, check in zip(expected, step.declared_checks, step.checks, strict=True):
            if (not _same_position(retained, slot) or check.ok is not True or check.attempt_index is not None
                    or (check.step, check.point, check.check) != (slot.step_id, slot.point, slot.check)
                    or len(check.declarations) != 1 or not _same_position(check.declarations[0], slot)):
                return False
    return True
