"""Exercise value-free projected declarations through both public runners."""
from copy import deepcopy
from dataclasses import asdict

import pytest

from refracto.report import BLOCKED, ERROR, FAILED, NOT_SELECTED, PASSED
from refracto.runner import run_flow, run_scenario
from tests.fakes import FakeRecorder
from tests.test_flow_declaration import included_bundle
from tests.test_flow_runtime import adapters, field, flow_path, request, scenario
from tests import test_flow_ui as ui_flow
from tests.test_scenario_include import include, leaf, parent, write_bundle


def inventory(step, sid, *locations):
    assert step.step_id == sid
    assert type(step.declared_checks) is tuple
    # Exact keys also rule out hidden parameters, field names or observed data.
    assert [asdict(item) for item in step.declared_checks] == [
        {"step_id": sid, "point": point, "index": index, "check": check}
        for point, index, check in locations
    ]


def linked_in_order(step):
    assert [check.declarations for check in step.checks] == [
        (declaration,) for declaration in step.declared_checks
    ]
    assert all(check.attempt_index is None for check in step.checks)


SUCCESS = ("response", 0, "success")
CLICK = (("request", 0, "request"), ("response", 0, "status_equals"))


@pytest.mark.parametrize("projection", ["backend", "e2e"])
def test_repeated_include_preserves_qualified_duplicate_checks_and_excludes_values(
        tmp_path, projection):
    child = leaf()
    child["steps"][0]["expect"]["response"] = [
        field("synthetic-first-field", "first-value"),
        {"check": "success"},
        field("synthetic-last-field", "last-value"),
    ]
    path, _ = write_bundle(tmp_path, parent([include("left"), include("right")]), child)
    bundle = adapters({("POST", "records"): {"json": {"success": True, "data": {
        "synthetic-first-field": "first-value", "synthetic-last-field": "different-value"}}}})
    report = run_scenario(path, bundle, projections=(projection,))
    assert report.status == FAILED and not report.passed
    assert len(bundle.api.sent) == 2
    left, right = report.domains[0].steps
    for prefix, step in (("left", left), ("right", right)):
        assert step.status == FAILED
        assert [item.ok for item in step.checks] == [True, True, False]
        inventory(step, f"{prefix}/create", ("response", 0, "field_equals"),
                  ("response", 1, "success"), ("response", 2, "field_equals"))
        linked_in_order(step)
    assert [entry[1] for entry in report.localize()] == ["left/create", "right/create"]


def test_unselected_parent_still_has_no_results(tmp_path):
    path, _ = write_bundle(tmp_path)
    bundle = adapters()
    report = run_scenario(path, bundle, projections=("backend",), level="excluded")
    assert report.status == NOT_SELECTED
    assert not report.domains and not bundle.api.sent


def test_flow_with_included_leaf_uses_fully_qualified_locations(tmp_path):
    path, _, _ = included_bundle(tmp_path)
    bundle = adapters({("POST", "records"): {"json": {"success": True, "data": {"id": 11}}}})
    report = run_flow(path, bundle, projections=("backend", "contract"))
    assert report.passed and len(bundle.api.sent) == 1
    backend, contract = report.scenarios[0].domains
    step, = backend.steps
    inventory(step, "create/setup/submit", SUCCESS)
    linked_in_order(step)
    summary, = contract.steps
    assert summary.declared_checks == step.declared_checks
    assert summary.checks[0].declarations == step.declared_checks


@pytest.mark.parametrize("projection", ["backend", "e2e"])
def test_repeated_scenario_distinguishes_real_failure_from_stopped_node(tmp_path, projection):
    path = flow_path(tmp_path, [scenario("reuse", [request("write")])],
                     repeat=["reuse", "reuse"])
    bundle = adapters({("POST", "write"): {"json": {"success": False}}})
    report = run_flow(path, bundle, projections=(projection,))
    assert len(bundle.api.sent) == 1 and report.status == FAILED
    first, stopped = report.domains[0].steps
    assert [first.status, stopped.status] == [FAILED, BLOCKED]
    inventory(first, "n0/write", SUCCESS)
    linked_in_order(first)
    inventory(stopped, "n1/write", SUCCESS)
    assert not stopped.checks and stopped.blocked_by == ["n0/write"]


@pytest.mark.parametrize("projection", ["frontend", "e2e"])
def test_ui_preflight_keeps_each_nodes_own_declarations_without_results(tmp_path, projection):
    class Unsupported(ui_flow.ObservedUi):
        def supports_stepwise_mode(self, mode):
            return False

    path = ui_flow.flow_path(tmp_path, [
        ui_flow.scenario("one", [ui_flow.click("go")]),
        ui_flow.scenario("two", [ui_flow.click("go")]),
    ])
    ui = Unsupported(2)
    report, _ = ui_flow.execute(path, ui, projection=projection)
    assert not ui.opened and not ui.permits
    assert [s.status for s in report.domains[0].steps] == [ERROR, BLOCKED]
    for index, node in enumerate(report.scenarios):
        step, = node.domains[0].steps
        inventory(step, f"node{index}/go", *CLICK)
        assert not step.checks


@pytest.mark.parametrize("projection", ["frontend", "e2e"])
def test_flow_cleanup_failure_cannot_inherit_last_ui_check(tmp_path, projection):
    class FailedClose(ui_flow.ObservedUi):
        def close_stepwise(self, context):
            super().close_stepwise(context)
            raise RuntimeError("synthetic-close-marker")

    path = ui_flow.flow_path(tmp_path, [ui_flow.scenario("one", [ui_flow.click("go")])])
    ui = FailedClose(1)
    report, _ = ui_flow.execute(path, ui, projection=projection)
    assert len(ui.closed) == len(ui.opened) == 1
    step, cleanup = report.domains[0].steps
    assert step.status == PASSED and cleanup.status == ERROR and report.status == FAILED
    inventory(step, "node0/go", *CLICK)
    linked_in_order(step)
    assert cleanup.step_id.startswith("@flow-close:")
    assert cleanup.declared_checks == () and not cleanup.checks


def test_missing_publication_and_stopped_replay_never_copy_unrelated_constraints(tmp_path):
    only_state = request("late", response=[])
    only_state["expect"] = {"backend_state": [{"check": "span_exists", "span": "read"}]}
    path = flow_path(tmp_path, [
        scenario("producer", [request("first")],
                 writes={"result": {"from_step": "first", "response_field": "missing"}}),
        scenario("consumer", [only_state]),
    ], parameters={"result": {}})
    bundle = adapters()
    report = run_flow(path, bundle, projections=("backend", "contract"))
    assert report.status == FAILED and len(bundle.api.sent) == 1
    produced, stopped = report.scenarios
    for domain in produced.domains:
        failure = domain.steps[-1]
        assert failure.status == ERROR and not failure.checks
        inventory(failure, "@flow-write:n0")
    backend, contract = [domain.steps[0] for domain in stopped.domains]
    assert backend.status == contract.status == BLOCKED
    assert not backend.checks and not contract.checks
    inventory(backend, "n1/late", ("backend_state", 0, "span_exists"))
    inventory(contract, "n1/late")


def test_recorder_error_is_distinct_from_an_authored_step_of_the_same_name(tmp_path):
    class LateFailure(FakeRecorder):
        reads = 0

        def responses(self):
            self.reads += 1
            if self.reads == 3:
                raise RuntimeError("synthetic-recorder-marker")
            return super().responses()

    path, _ = write_bundle(tmp_path, parent([include(), request("_recorder")]))
    bundle = adapters(recorder=LateFailure)
    report = run_scenario(path, bundle, projections=("backend",))
    assert report.status == FAILED
    first, authored, synthetic = report.domains[0].steps
    assert first.status == authored.status == PASSED
    assert synthetic.status == ERROR and not synthetic.checks
    inventory(authored, "_recorder", SUCCESS)
    linked_in_order(authored)
    inventory(synthetic, "_recorder")


def test_frontend_preflight_cannot_claim_direct_api_or_backend_checks(tmp_path):
    path, _ = write_bundle(tmp_path, parent([include(), ui_flow.click("next")]))
    ui = ui_flow.ObservedUi(1)
    bundle = adapters()
    bundle.ui = ui
    report = run_scenario(path, bundle, projections=("frontend",), mock_plan=ui.plan())
    first, second = report.domains[0].steps
    assert not ui.opened and not ui.permits and not bundle.api.sent
    assert first.status == ERROR and second.status == BLOCKED
    assert not first.checks and not second.checks
    inventory(first, "setup/create")
    inventory(second, "next", *CLICK)


def test_backend_wait_and_ui_exclusion_have_empty_inventory_and_preserve_scope_notes(tmp_path):
    visible = {"ui": [{"check": "visible", "anchor": "status"}]}
    path, _ = write_bundle(tmp_path, parent([
        {"id": "start", "do": "open", "target": "page", "expect": visible},
        {"id": "hold", "do": "wait", "duration": 1, "expect": deepcopy(visible)},
        include(),
    ]))
    waits = []
    report = run_scenario(path, adapters(), projections=("backend",), sleep=waits.append)
    start, hold, final = report.domains[0].steps
    assert report.passed and waits == [0.001]
    assert start.status == "NOT_APPLICABLE" and hold.status == "COMPLETED"
    for step in (start, hold):
        assert step.not_checked and not step.checks
        assert step.declared_checks == ()
    inventory(final, "setup/create", SUCCESS)
    linked_in_order(final)
