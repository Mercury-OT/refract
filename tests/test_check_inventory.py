"""Additive, projected, value-free declaration positions."""
from dataclasses import asdict
import inspect

import pytest

from refracto.declaration.model import Assertion, Expect, RequestTemplate, Step
from refracto.report import BLOCKED, PASSED, CheckResult, DomainResult, StepResult


def test_report_links_are_additive_and_keyword_only():
    from refracto.report import DeclaredCheck

    declaration = DeclaredCheck("create", "response", 0, "success")
    with pytest.raises(AttributeError):
        declaration.index = 10
    check = CheckResult("response", "success", True, "detail", "create")
    result = StepResult("create", PASSED, [check])
    assert not result.declared_checks and not check.declarations and check.attempt_index is None
    linked = CheckResult("response", "success", True, "detail", "create",
                         declarations=(declaration,), attempt_index=0)
    annotated = StepResult("create", PASSED, [linked], declared_checks=(declaration,))
    assert (annotated, repr(annotated)) == (result, repr(result))
    for kind, field in ((CheckResult, "declarations"), (CheckResult, "attempt_index"),
                        (StepResult, "declared_checks")):
        assert inspect.signature(kind).parameters[field].kind is inspect.Parameter.KEYWORD_ONLY


def test_scope_and_duplicate_slots_are_independent_of_evidence():
    from refracto.inventory import declared

    secret = "private-synthetic"
    request = RequestTemplate("POST", secret, headers={"If-Match": secret})
    expect = Expect(frontend=[Assertion("visible", {"anchor": secret})],
                    response=[Assertion("field_equals", {"field": secret, "value": secret})] * 2,
                    backend_state=[Assertion("span_exists", {"name": secret})])
    step = Step("node/setup/create", request, expect, action="click", request_asserted=True)
    ui = [("frontend", 0, "visible")]
    shape = [("request", 0, "request")]
    response = [("response", index, "field_equals") for index in (0, 1)]
    state = [("backend_state", 0, "span_exists")]
    for projection, expected in {
        "frontend": ui + shape + response, "e2e": ui + shape + response + state,
        "backend": shape + [("request", 1, "headers")] + response + state, "contract": response,
    }.items():
        inventory = declared(step, projection)
        assert [(item.point, item.index, item.check) for item in inventory] == expected
        assert all(item.step_id == step.id and secret not in str(asdict(item)) for item in inventory)


def test_ambiguous_partial_group_does_not_acquire_an_invented_link():
    from types import SimpleNamespace
    from refracto.inventory import attach

    step = Step("contract", RequestTemplate("GET", "items"),
                Expect(response=[Assertion("has"), Assertion("has")]))
    observed = CheckResult("response", "has", False, step="contract")
    result = StepResult("contract", "FAILED", [observed])
    domain = DomainResult("backend", [result])
    attach(domain, SimpleNamespace(steps=[step]))
    assert len(result.declared_checks) == 2 and not observed.declarations


def test_legal_recorder_id_cannot_annotate_a_second_synthetic_failure():
    from types import SimpleNamespace
    from refracto.inventory import attach

    step = Step("_recorder", RequestTemplate("GET", "items"), Expect(response=[Assertion("success")]))
    domain = DomainResult("backend", [StepResult("_recorder", BLOCKED), StepResult("_recorder", "ERROR")])
    assert attach(domain, SimpleNamespace(steps=[step])) is domain
    assert len(domain.steps[0].declared_checks) == 1
    assert domain.steps[1].declared_checks == ()


@pytest.mark.parametrize("projection", ["backend", "e2e"])
@pytest.mark.parametrize("first", [True, False])
def test_preflight_retains_unobservable_requestless_state(tmp_path, projection, first):
    from refracto.report import ERROR
    from tests.test_execution_evidence_repairs import adapters, run
    from tests.test_flow_runtime import scenario

    wait = {"id": "pause", "do": "wait", "duration": 0}
    state = {"id": "observe", "do": "wait", "duration": 0,
             "expect": {"backend_state": [{"check": "span_exists", "span": "event"}]}}
    document = scenario("probe", [state] if first else [wait, state])
    bundle = adapters()
    result = run(tmp_path, document, bundle, projection).domains[0].steps[-1]
    assert result.status == (ERROR if first else BLOCKED)
    assert not result.checks and not bundle.api.sent
    assert len(result.declared_checks) == 1
    assert result.declared_checks[0].check == "span_exists"
