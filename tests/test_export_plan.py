"""Only the approved, unbound declaration surface belongs in both export profiles."""
import hashlib
import json

import pytest

from refracto.declaration.expansion import expansion_view
from refracto.declaration.loader import load_flow, load_scenario
from refracto.declaration.run_values import bind_run_values
from tests import test_flow_declaration as flows
from tests import test_scenario_include as includes
from tests import test_file_upload_core as uploads


def export(plan):
    from refracto.export_plan import _symbolic

    return json.loads(json.dumps(_symbolic(plan), allow_nan=False))


def source(tmp_path, raw):
    path = tmp_path / "private-source.yaml"
    path.write_text(json.dumps(raw))
    return path


def test_symbolic_projection_keeps_positions_and_expected_data_only(tmp_path):
    doc = includes.leaf(parameters={
        "name": "private-default", "salt": {"from_run": "unique"},
        "composite": {"concat": ["private-prefix", {"from_parameter": "salt"}]},
        "unknown": {"private-key": "private-value"},
    })
    doc["description"] = "private-description"
    request = doc["steps"][0]["do"]["request"]
    request["body"]["input"] = "private-body"
    request["headers"] = {"X-Private-Header": {"from_parameter": "composite"},
                          "X-Other": "private-header-value"}
    request["query"] = {"filter": "private-query"}
    expected = [False, 0, "", None]
    doc["steps"][0]["expect"]["response"] = [
        {"check": "field_equals", "field": f"field{index}", "value": item}
        for index, item in enumerate(expected)
    ] + [{"check": "field_equals", "field": "photo", "value": {"id": [1, 2]}},
         {"check": "field_equals", "field": "label", "value": {"from_parameter": "name"}}]
    plan = load_scenario(source(tmp_path, doc))
    plan.steps[0].expect.response[0].params["extra"] = "private-extra"
    plan.source_lookup["create"]["extra"] = "private-metadata"
    result = export(plan)
    assert "private-" not in json.dumps(result).lower()
    assert result["parameters"]["salt"] == {"kind": "run-value", "from_run": "unique"}
    assert result["parameters"]["composite"]["parts"][1]["from_parameter"] == "salt"
    assert result["parameters"]["unknown"] == {"kind": "withheld"}
    step = result["steps"][0]
    assert step["do"]["request"]["path"] == [{"kind": "literal", "value": "records"}]
    positions = [p["index"] for p in step["declared_checks"] if p["point"] == "response"]
    assert positions == list(range(6))
    checks = step["expect"]["response"]
    actual = [item["value"]["value"] for item in checks[:4]]
    assert actual == expected and list(map(type, actual)) == list(map(type, expected))
    assert checks[4]["value"]["kind"] == "object"
    assert checks[5]["value"] == {"kind": "reference", "from_parameter": "name"}
    assert checks[5]["field"] == {"kind": "literal", "value": "label"}
    assert expansion_view(plan)["steps"][0]["do"]["request"]["headers"]["entries"]
    with pytest.raises(ValueError):
        export(bind_run_values(plan)[0])


def test_pure_include_root_and_alias_survive_source_deletion(tmp_path):
    child = includes.leaf()
    child["results"] = {"record_id": {"from_step": "create", "response_field": "id"}}
    path, leaf = includes.write_bundle(tmp_path, child=child)
    expected = hashlib.sha256(path.read_bytes()).hexdigest()
    child_pin = hashlib.sha256(leaf.read_bytes()).hexdigest()
    plan = load_scenario(path)
    leaf.unlink()
    path.unlink()
    path.with_suffix(".includes.json").unlink()
    result = export(plan)
    assert result["sha256"] == expected and result["steps"][0]["id"] == "setup/create"
    assert result["dependencies"] == {"shared.create": {"sha256": child_pin}}
    assert result["include_user_mappings"] == {"setup": {"editor": "editor"}}
    assert result["included_results"]["setup"]["record_id"]["from_step"] == "setup/create"
    assert result["steps"][0]["source"]["sha256"] == child_pin
    assert "create.yaml" not in json.dumps(result)


@pytest.mark.parametrize("selector", [
    {"key": "id"}, {"matching": {"code": {"from_parameter": "name"}}, "member_field": "id"}])
def test_symbolic_step_references_never_use_bound_paths(tmp_path, selector):
    doc = includes.leaf()
    ref = {"from_step": "create", "response_field": "record", **selector}
    doc["steps"].append({"id": "read", "do": {"request": {"method": "GET", "path": ["records", ref]}}})
    value = export(load_scenario(source(tmp_path, doc)))["steps"][1]["do"]["request"]["path"][1]
    assert value["from_step"] == "create" and value["response_field"] == "record"
    if "key" in selector:
        assert value["key"] == "id" and "matching" not in value
    else:
        assert value["matching"]["code"]["from_parameter"] == "name" and value["member_field"] == "id"


def test_flow_preserves_pins_and_invocations_without_local_names(tmp_path):
    path = flows.included_bundle(tmp_path)[0]
    flow = load_flow(path)
    result = export(flow)
    assert result["sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
    assert result["manifest_sha256"] == hashlib.sha256(path.with_suffix(".scenarios.json").read_bytes()).hexdigest()
    assert result["dependencies"]["records.create"]["includes"]["shared.create"]["sha256"]
    text = json.dumps(result)
    assert all(term not in text for term in ("shared.yaml", "scenario-0.yaml", "Initial", str(tmp_path)))
    node = result["scenarios"][0]
    assert node["write_flow"]["record_id"]["from_step"] == "create/setup/submit"
    step = result["execution"]["steps"][0]
    assert step["id"] == "create/setup/submit"
    assert step["user"] == "tester" and step["source"]["source_user"] == "operator"
    assert result["execution"]["include_user_mappings"] == {"create/setup": {"operator": "tester"}}


def test_fill_and_upload_file_omit_path_and_file_data(tmp_path):
    data = b"private-file-contents"
    doc = uploads.declaration(data, body={"caption": "private-caption"})
    doc["steps"].insert(0, {"id": "fill", "do": "fill", "target": "caption", "value": "private-fill"})
    result = export(load_scenario(uploads.write(tmp_path, doc, data=data)))
    rendered = json.dumps(result)
    assert all(term not in rendered for term in ("private-", "asset.bin", str(tmp_path)))
    assert result["steps"][0]["value"] == {"kind": "withheld"}
    assert result["steps"][1]["do"]["request"]["files"][0]["sha256"] == hashlib.sha256(data).hexdigest()


def test_response_header_with_same_name_as_request_is_not_a_disclosure_route(tmp_path):
    doc = includes.leaf()
    step = doc["steps"][0]
    step["do"]["request"]["headers"] = {"X-Private-Header": "private-header-value"}
    step["expect"]["response"] = [
        {"check": "header_equals", "header": "x-private-header", "value": "private-header-value"},
        {"check": "header_absent", "header": "X-Optional"}]
    data = export(load_scenario(source(tmp_path, doc)))
    assert "private-" not in json.dumps(data).lower()
    first, second = data["steps"][0]["expect"]["response"]
    assert first == {"check": "header_equals", "header": {"kind": "withheld"}, "value": {"kind": "withheld"}}
    assert second["header"]["value"] == "X-Optional"


def test_new_sensitive_marker_fails_closed_even_for_previously_visible_fields(tmp_path, monkeypatch):
    plan = load_scenario(source(tmp_path, includes.leaf()))
    marker = type(plan.steps[0]).__dataclass_fields__["target"]
    monkeypatch.setattr(marker, "metadata", {"sensitive": True})
    with pytest.raises(ValueError, match="sensitivity review"):
        export(plan)


def test_expansion_retains_input_while_report_does_not_reinterpret_literal_reference_data(tmp_path):
    doc = includes.leaf(parameters={"name": {"literal": {"from_step": "private-field", "response_field": "key"}}})
    plan = load_scenario(source(tmp_path, doc))
    assert expansion_view(plan)["parameters"]["name"]["kind"] == "object"
    data = export(plan)
    assert data["parameters"]["name"]["kind"] == "withheld"
    assert "private-field" not in json.dumps(data)


def test_object_id_and_ui_request_are_symbolic_and_not_an_api_action(tmp_path):
    doc = includes.leaf()
    ref = {"from_step": "create", "response_field": "id"}
    doc["steps"].append({
        "id": "edit", "do": "click", "target": "edit", "object_id": ref,
        "expect": {
            "request": {"method": "GET", "path": ["records", ref], "headers": {"X-Test": "private-header"}},
            "response": [{"check": "field_equals", "field": "id", "value": ref}],
        }})
    data = export(load_scenario(source(tmp_path, doc)))
    step = data["steps"][1]
    assert step["do"] == "click" and step["object_id"] == {"kind": "reference", **ref}
    assert step["expect"]["request"]["path"][1] == step["object_id"]
    assert step["expect"]["response"][0]["value"] == step["object_id"]
    assert "private-header" not in json.dumps(data)
    request = [loc for loc in step["declared_checks"] if loc["point"] == "request"]
    assert [loc["index"] for loc in request] == [0, 1]


def test_file_selection_only_exposes_approved_hash(tmp_path):
    data = b"private-selection-data"
    doc = uploads.declaration(data)
    descriptor = doc["steps"][0]["do"]["request"]["files"]["attachment"]
    doc["steps"].insert(0, {"id": "choose", "do": "select_file", "target": "attachment", "file": descriptor.copy()})
    result = export(load_scenario(uploads.write(tmp_path, doc, data=data)))
    assert result["steps"][0]["file"] == {"sha256": descriptor["sha256"]}
    assert all(term not in json.dumps(result) for term in ("private-", "asset.bin"))


def test_flow_keeps_order_mapping_and_distinct_parameter_slots_across_invocations(tmp_path):
    node = {"scenario": "records.create", "with_users": {"operator": "tester"}}
    path, _ = flows.bundle(tmp_path, document=flows.flow(calls=[dict(node, id="a"), dict(node, id="b", with_users=dict(node["with_users"]))]))
    data = export(load_flow(path))
    assert [n["id"] for n in data["scenarios"]] == ["a", "b"]
    assert all(n["with_users"] == node["with_users"] for n in data["scenarios"])
    assert data["parameters"]["name"] == {"initialized": True}
    assert [s["id"] for s in data["execution"]["steps"]] == ["a/submit", "b/submit"]
    for node, step in zip(data["scenarios"], data["execution"]["steps"]):
        ref, = step["do"]["request"]["body"]["references"]
        assert node["read_inputs"][ref["from_parameter"]] == "name"


@pytest.mark.parametrize("order", [("name", "region"), ("region", "name")])
def test_include_origin_is_authored_name_even_when_generated_slot_moves_or_collides(tmp_path, order):
    # An authored lookalike forces the compiler to escape its generated slot.
    raw = includes.parent(parameters={"@include:setup:0": "hidden-root"})
    child = includes.leaf(parameters=dict.fromkeys(order, "hidden-default"))
    path, _ = includes.write_bundle(tmp_path, raw, child)
    plan = load_scenario(path)
    assert "@include:setup:0" not in plan.parameter_origins
    plan.parameter_origins["@@include:setup:0"]["other"] = "hidden-extra"
    data = export(plan)
    assert data["parameter_origins"] == {
        slot: {"name": name, "scenario_id": child["scenario"], "include_step_id": "setup"}
        for slot, name in zip(("@@include:setup:0", "@include:setup:1"), order)
    }
    ref, = data["steps"][0]["do"]["request"]["body"]["references"]
    assert data["parameter_origins"][ref["from_parameter"]]["name"] == "name"
    assert "hidden-" not in json.dumps(data)
    assert "parameter_origins" not in expansion_view(plan)


@pytest.mark.parametrize("order", [("name", "region"), ("region", "name")])
def test_reordered_flow_slots_identify_scheduled_and_included_parameters(tmp_path, order):
    path, _, _ = flows.included_bundle(tmp_path)
    flow = load_flow(path)
    data = export(flow)
    assert data["execution"]["parameter_origins"]["@flow-read:create:0"] == {
        "name": "name", "scenario_id": "records.create", "flow_node_id": "create"}
    # Build a fresh pinned composition with both scheduled and included slots.
    child = includes.leaf(parameters=dict.fromkeys(order, "hidden-included"))
    root = includes.parent(parameters=dict.fromkeys(order, "hidden-scheduled"))
    caller, _ = includes.write_bundle(tmp_path, root, child)
    calls = [{"id": sid, "scenario": root["scenario"], "with_users": {"editor": "tester"}}
             for sid in ("left", "right")]
    path.write_text(json.dumps(flows.flow(calls=calls, parameters={})))
    path.with_suffix(".scenarios.json").write_text(json.dumps({
        "manifest_version": 1, "scenarios": {root["scenario"]: {
            "path": caller.name, "sha256": hashlib.sha256(caller.read_bytes()).hexdigest(),
            "includes_sha256": hashlib.sha256(caller.with_suffix(".includes.json").read_bytes()).hexdigest(),
        }}}))
    data = export(load_flow(path))["execution"]
    assert "hidden-" not in json.dumps(data)
    assert data["parameter_origins"].keys() == data["parameters"].keys()
    for sid, step in zip(("left", "right"), data["steps"]):
        for index, name in enumerate(order):
            assert data["parameter_origins"][f"@flow-input:{sid}:{index}"] == {
                "name": name, "scenario_id": root["scenario"], "flow_node_id": sid}
        ref, = step["do"]["request"]["body"]["references"]
        assert data["parameter_origins"][ref["from_parameter"]] == {
            "name": "name", "scenario_id": child["scenario"], "include_step_id": f"{sid}/setup",
            "flow_node_id": sid}
