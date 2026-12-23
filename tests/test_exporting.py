"""Exercise the core document factory through public executions with synthetic data."""
from dataclasses import fields
import json

import pytest

from refracto.declaration.loader import load_scenario, load_flow
from refracto.report import CheckResult
from refracto.runner import run_scenario
from tests.test_flow_runtime import adapters, field, flow_path, request, scenario


SECRET = "private-runtime-value"


def write(tmp_path, steps, **kwargs):
    path = tmp_path / "record.yaml"
    path.write_text(json.dumps(scenario("record", steps, **kwargs)))
    return path


def bundle(value):
    return adapters({("POST", "first"): {"json": {"success": True, "data": {"key": value}}}})


@pytest.mark.parametrize("observed", [None, 0, False, "", SECRET])
def test_difference_is_structured_and_sensitive(tmp_path, observed):
    path = write(tmp_path, [request("first", response=[field("key", "required")])])
    result = run_scenario(path, bundle(observed), projections=("backend",))
    check = result.domains[0].checks[0]
    diff = check.scalar_difference
    assert not check.ok and diff.present and diff.value is observed
    assert diff.field == "key" and SECRET not in repr(result) + repr(diff)
    metadata = {f.name: f for f in fields(CheckResult)}["scalar_difference"]
    assert metadata.metadata["sensitive"] and not metadata.compare and not metadata.repr


def test_missing_scalar_differs_from_null_without_container_disclosure(tmp_path):
    path = write(tmp_path, [request("first", response=[field("key", "required"), field("missing", "required")])])
    result = run_scenario(path, bundle([SECRET]), projections=("backend",))
    comparison, missing = result.domains[0].checks
    assert not comparison.ok and comparison.scalar_difference is None
    assert not missing.ok and not missing.scalar_difference.present


def test_local_metadata_and_default_documents_use_the_same_loaded_declaration(tmp_path):
    from refracto.exporting import ExecutionHost, ExportFields, declaration_document, run_document

    path = write(tmp_path, [request("first", response=[field("key", "required")])])
    source = declaration_document(path)
    assert source["export_version"] == 1 and source["kind"] == "scenario"
    assert not {"report", "status", "warning"} & source.keys()
    host = ExecutionHost(bundle(SECRET), fields=ExportFields(responses=frozenset({("first", "key")})))
    for full in (False, True):
        doc = run_document(path, host, projections=("backend", "contract"), full_local=full)
        assert doc["declaration"] == source["declaration"]
        assert doc["report"]["status"] == "FAILED"
        assert (SECRET in json.dumps(doc)) is full
        assert ("warning" in doc) is full
        assert doc["profile"] == ("full-local" if full else "default")
        first = doc["report"]["domains"][0]["steps"][0]
        assert first["checks"][0]["ok"] is False
        assert first["checks"][0]["declarations"] == first["declared_checks"]
    assert len(host.adapters.api.sent) == 2


@pytest.mark.parametrize("full", [False, True])
def test_hidden_runtime_fields_and_degraded_scope(tmp_path, full):
    from refracto.exporting import run_document
    from tests.test_execution_evidence_repairs import declaration

    path = tmp_path / "test.yaml"
    path.write_text(json.dumps(declaration()))
    document = run_document(path, adapters(), projections=["backend"], full_local=full)
    report = document["report"]
    assert report["status"] == "DEGRADED"
    first = report["domains"][0]["steps"][0]
    assert first["skipped"] == ["state_probe_unavailable"]
    assert first["declared_checks"][-1]["point"] == "backend_state"
    assert not any(item["point"] == "backend_state" for item in first["checks"])
    assert "trace_id" not in json.dumps(document)


@pytest.mark.parametrize("full", [False, True])
def test_closed_reason_and_blocker_chain_never_serialize_report_generically(tmp_path, full, monkeypatch):
    import dataclasses
    from refracto.exporting import run_document

    path = write(tmp_path, [request("first"), request("last")])
    host = adapters()

    def broken(spec, credentials):
        raise ConnectionError(SECRET)

    def forbidden(*args, **kwargs):
        raise AssertionError("generic serialization")

    host.api.send = broken
    monkeypatch.setattr(dataclasses, "asdict", forbidden)
    document = run_document(path, host, projections=["backend"], full_local=full)
    assert SECRET not in json.dumps(document)
    assert document["report"]["status"] == "FAILED"
    first, last = document["report"]["domains"][0]["steps"]
    assert first["reason"] == "API request failed (ConnectionError)"
    assert first["declared_checks"] and first["checks"] == []
    assert last["status"] == "BLOCKED" and last["blocked_by"] == ["first"]


def test_ui_adapter_is_not_a_source_of_exportable_skip_text(tmp_path):
    from refracto.exporting import run_document
    from refracto.ports import UiActionResult
    from tests.test_flow_ui import click
    from tests.ui_support import ScriptedUi

    path = write(tmp_path, [click("edit")])
    host = adapters()
    host.ui = ScriptedUi()
    host.ui.perform_step = lambda *args, **kwargs: UiActionResult(skip_reason=SECRET)
    document = run_document(path, host, projections=["e2e"], full_local=True)
    assert SECRET not in json.dumps(document)
    assert document["report"]["domains"][0]["steps"][0]["skipped"] == ["action_skipped"]


def test_explicit_frontend_host_uses_mock_plan_but_never_exports_fixtures(tmp_path):
    from refracto.exporting import ExecutionHost, run_document
    from tests.test_flow_ui import click
    from tests.ui_support import ScriptedUi, response

    host = adapters()
    host.ui = ScriptedUi(count=1, payloads=[response({"name": SECRET})])
    path = write(tmp_path, [click("edit")])
    execution = ExecutionHost(host, mock_plan=host.ui.plan())
    document = run_document(path, execution, projections=["frontend"])
    assert SECRET not in json.dumps(document)
    assert document["report"]["status"] == "PASSED"
    assert document["report"]["domains"][0]["not_checked"] == ["mock_evidence_only"]
    assert len(host.ui.permits) == 1 and not host.api.sent


def test_repeated_flow_is_not_flattened(tmp_path):
    from refracto.exporting import declaration_document, run_document

    path = flow_path(tmp_path, [scenario("read", [request("first")])], repeat=["read", "read"])
    source = declaration_document(path, flow=True)
    document = run_document(path, adapters(), flow=True, projections=("backend", "contract"))
    assert source["declaration"] == document["declaration"]
    report = document["report"]
    assert "domains" not in report and report["status"] == "PASSED"
    assert [item["node_id"] for item in report["scenarios"]] == ["n0", "n1"]
    for index, node in enumerate(report["scenarios"]):
        for domain in node["domains"]:
            assert domain["steps"][0]["declared_checks"][0]["step_id"] == f"n{index}/first"


def test_sensitive_metadata_can_only_reduce_public_selection(monkeypatch):
    from refracto.exporting import _check

    definition = next(item for item in fields(CheckResult) if item.name == "check")
    monkeypatch.setattr(definition, "metadata", {"sensitive": True})
    with pytest.raises(ValueError, match="sensitive field"):
        _check(CheckResult("response", SECRET, True))


@pytest.mark.parametrize("selected", [[], ["backend", "backend"], ["contract"], ["unknown"]])
def test_invalid_projection_set_prevents_execution(tmp_path, selected):
    from refracto.exporting import run_document

    host = adapters()
    path = write(tmp_path, [request("first")])
    with pytest.raises(ValueError):
        run_document(path, host, projections=selected)
    assert not host.api.sent


@pytest.mark.parametrize("field_name", ["declarations", "object_poll", "response_origin"])
def test_parent_sensitive_marker_blocks_nested_selection(monkeypatch, field_name):
    from refracto.exporting import _step
    from refracto.report import ObjectPollResult, StepResult

    check = CheckResult("response", "has", True)
    step = StepResult("id", "PASSED", checks=[check], object_poll=ObjectPollResult(1, 1))
    definition = next(item for item in fields(check if field_name == "declarations" else step)
                      if item.name == field_name)
    monkeypatch.setattr(definition, "metadata", {"sensitive": True})
    with pytest.raises(ValueError, match="sensitive field"):
        _step(step, None)


@pytest.mark.parametrize("form", ["flow", "include", "collision"])
def test_reordering_private_parameter_never_reassigns_authorization(tmp_path, form):
    from refracto.disclosure import LocalData, ExportFields
    from refracto.declaration.run_values import bind_projection_values
    from tests.test_scenario_include import parent, leaf, write_bundle

    position = {"flow": "@flow-input:n0:0", "include": "@include:setup:0",
                "collision": "@@include:setup:0"}[form]
    policy = ExportFields(parameters=frozenset({position}))
    for order in [{"name": "ordinary", "hidden": SECRET}, {"hidden": SECRET, "name": "ordinary"}]:
        if form == "flow":
            plan = load_flow(flow_path(tmp_path, [scenario("one", [request("first")], parameters=order)]))
            root = plan.scenario
        else:
            root_params = {"@include:setup:0": "collision"} if form == "collision" else {}
            plan = load_scenario(write_bundle(tmp_path, parent(parameters=root_params), leaf(parameters=order))[0])
            root = plan
        assert position in root.parameters
        assert LocalData(plan, policy).parameters(bind_projection_values(root, ("backend",))) == {}


def test_public_export_rejects_mutable_plan_substitution(tmp_path):
    from refracto.exporting import declaration_document, run_document

    path = write(tmp_path, [request("first", response=[field("key", "required")])])
    original = load_scenario(path)
    original.steps[0].expect.response[0].params["value"] = SECRET
    host = bundle(SECRET)
    with pytest.raises(TypeError):
        declaration_document(original)
    with pytest.raises(TypeError):
        run_document(original, host, projections=["backend"])
    assert not host.api.sent
