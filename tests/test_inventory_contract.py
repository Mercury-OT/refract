"""A contract diff belongs to an endpoint group, never to each assertion."""
from dataclasses import asdict

import pytest

from refracto.declaration.model import Assertion, Expect, Input, RequestTemplate, RunUnique, Step
from refracto.projection import contract
from refracto.report import BLOCKED, DEGRADED, EMPTY, ERROR, FAILED, PASSED, DeclaredCheck, StepResult
from tests.fakes import FakeNormalizer
from tests.test_contract import _resp, _scenario


def _step(sid, *fields):
    return Step(sid, RequestTemplate("POST", "records"),
                Expect(response=[Assertion("has", {"field": name}) for name in fields]))


def _record(sid, *fields):
    return _resp("POST", "records", 200, fields, step_id=sid)


def _group(sid, *names):
    return tuple(DeclaredCheck(sid, "response", index, name) for index, name in enumerate(names))


@pytest.mark.parametrize("drift", [False, True])
def test_diff_is_grouped_by_expanded_step_even_with_duplicate_names_and_shared_paths(drift):
    first = _step("setup/create", "marker-name", "marker-code", "marker-code")
    first.action, first.target, first.request_asserted = "click", "submit", True
    first.expect.frontend = [Assertion("visible", {"anchor": "marker-ui"})]
    first.expect.backend_state = [Assertion("span_exists", {"name": "marker-state"})]
    first.request.headers = {"If-Match": "marker-header"}
    other = _step("contract", "marker-id")
    records = [_record("contract", "marker-id"), _record("setup/create", "marker-name",
                                                         "missing" if drift else "marker-code")]
    result = contract.run(_scenario([first, other]), records, FakeNormalizer())
    assert result.status == (FAILED if drift else PASSED)
    summary, = result.steps
    diff, = summary.checks
    first_group = _group("setup/create", "has", "has", "has")
    inventory = first_group + _group("contract", "has")
    assert summary.declared_checks == inventory
    assert diff.declarations == (first_group if drift else inventory)
    assert diff.step == ("setup/create" if drift else "contract")
    assert diff.check == "diff" and diff.ok is not drift and diff.attempt_index is None
    assert "marker-" not in repr([asdict(item) for item in summary.declared_checks])


def test_several_mismatches_each_link_only_their_own_endpoint():
    scenario = _scenario([_step("first", "id"), _step("second", "id", "name"), _step("last", "id")])
    result = contract.run(scenario, [_record("second", "name"), _record("last", "id")], FakeNormalizer())
    summary, = result.steps
    first = _group("first", "has")
    second = _group("second", "has", "has")
    assert summary.declared_checks == first + second + _group("last", "has")
    assert [(c.step, c.declarations) for c in summary.checks] == [("first", first), ("second", second)]
    assert all(not c.ok for c in summary.checks)


@pytest.mark.parametrize("drift", [False, True])
def test_unavailable_endpoint_is_not_counted_as_evaluated_even_if_its_id_is_contract(drift):
    unavailable = _step("contract")
    unavailable.expect.response = [Assertion("header_absent", {"header": "Location"})]
    scenario = _scenario([unavailable, _step("read", "id")])
    result = contract.run(scenario, [_record("read", "other" if drift else "id")], FakeNormalizer())
    error, summary = result.steps
    assert error.step_id == summary.step_id == "contract"
    assert result.status == FAILED and error.status == ERROR and error.checks == []
    assert error.declared_checks == _group("contract", "header_absent")
    assert summary.status == (FAILED if drift else PASSED)
    assert summary.declared_checks == _group("read", "has")
    assert len(summary.checks) == 1 and summary.checks[0].declarations == summary.declared_checks


@pytest.mark.parametrize("failure", ["unbound", "provider", "provenance"])
def test_global_contract_error_lists_all_candidate_response_checks_without_claiming_results(failure):
    scenario = _scenario([_step("contract", "id"), _step("read", "name", "code")])
    if failure == "unbound":
        scenario.inputs = [Input("marker", RunUnique())]
    records = [_record("contract", "id"), _record("read", "name", "code")]
    if failure == "provider":
        records[1].session_generation = None
    result = contract.run(scenario, records, FakeNormalizer(),
                          execution_steps=[] if failure == "provenance" else None)
    error, = result.steps
    assert error.status == ERROR and result.checks == []
    assert error.declared_checks == _group("contract", "has") + _group("read", "has", "has")


def test_blocked_endpoint_uses_declaration_without_copying_backend_inventory():
    first = _step("start", "id")
    first.on_failure = "stop"
    scenario = _scenario([first, _step("contract", "id", "name")])
    executed = StepResult("start", FAILED, user="actor1", session_generation=1)
    blocked = StepResult("contract", BLOCKED, user="actor1", blocked_by=["start"])
    blocked.declared_checks = _group("other", "has")
    result = contract.run(scenario, [_record("start", "id")], FakeNormalizer(),
                          execution_steps=[executed, blocked])
    summary, blocked_result = result.steps
    assert result.status == DEGRADED
    assert summary.status == PASSED and summary.declared_checks == _group("start", "has")
    assert summary.checks[0].declarations == summary.declared_checks
    assert blocked_result.status == BLOCKED and blocked_result.checks == []
    assert blocked_result.declared_checks == _group("contract", "has", "has")
    assert blocked_result.blocked_by == ["start"]


def test_transport_only_endpoint_does_not_gain_response_assertions():
    bare = _step("bare")
    assert contract.run(_scenario([bare]), [], FakeNormalizer()).status == EMPTY
    result = contract.run(_scenario([bare, _step("read", "id")]), [_record("read", "id")], FakeNormalizer())
    summary, = result.steps
    assert summary.status == FAILED and summary.declared_checks == _group("read", "has")
    diff, = summary.checks
    assert not diff.ok and diff.step == "bare" and diff.declarations == ()


def test_transport_only_evaluation_can_still_have_an_empty_summary_group():
    unavailable = _step("missing")
    unavailable.expect.response = [Assertion("header_absent", {"header": "Location"})]
    result = contract.run(_scenario([unavailable, _step("bare")]), [_record("bare")], FakeNormalizer())
    error, summary = result.steps
    assert result.status == FAILED and error.declared_checks == _group("missing", "header_absent")
    assert summary.status == PASSED and summary.declared_checks == ()
    assert len(summary.checks) == 1 and summary.checks[0].declarations == ()


def test_nonfinal_provider_attempt_does_not_become_an_observed_terminal_response():
    record = _record("read", "id")
    record.is_final = False
    result = contract.run(_scenario([_step("read", "id")]), [record], FakeNormalizer())
    summary, = result.steps
    diff, = summary.checks
    assert result.status == FAILED and not diff.ok
    assert summary.declared_checks == diff.declarations == _group("read", "has")
    assert diff.attempt_index is None
