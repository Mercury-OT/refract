"""Real declarations and synthetic targets through Studio's execution boundary."""
import hashlib
import json
from pathlib import Path
import shutil
from types import SimpleNamespace

import pytest

from studio import execution
from studio.execution import StudioError, catalog, execute


ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = (ROOT, True, None, ())
MINIMAL = ROOT / "examples/minimal/scenarios/create_and_delete.yaml"


def selection(entry, **overrides):
    return {"key": entry["key"], "revision": entry["revision"], "target": "operator",
            "projection": "backend", "full_local": False, **overrides}


def no_factory(_):
    pytest.fail("discovery or rejected action invoked a host")


def test_catalog_dependent_invalid_and_offline(tmp_path, monkeypatch):
    monkeypatch.setattr(execution, "import_module", no_factory)
    monkeypatch.setattr(execution, "sample_host", no_factory)
    assert all(e["document"] for e in catalog(*EXAMPLES))
    root = tmp_path / "project"
    shutil.copytree(ROOT / "examples/flow", root)
    (root / "bad.yml").write_text("scenario: [sensitive")
    (root / "link.yaml").symlink_to(MINIMAL)
    (root / "external").symlink_to(MINIMAL.parent)
    (root / ".hidden").mkdir()
    (root / ".hidden/skip.yaml").write_bytes(MINIMAL.read_bytes())
    entries = catalog(root, False, "not_installed:build", ("backend",))
    assert len(entries) == 5
    assert "sensitive" not in json.dumps(entries)
    assert sum(e["error"] == "Requires a scheduled Flow" for e in entries) == 3
    broken = next(e for e in entries if e["key"] == "bad.yml")
    assert broken["error"] and not broken["document"] and not broken["targets"]
    assert not next(e for e in entries if e["kind"] == "flow")["error"]
    for entry in catalog(root, False, None, ()):
        assert not entry["targets"]


@pytest.mark.parametrize("overrides", [
    {"target": "unapproved:factory"}, {"projection": "frontend"}, {"projection": "contract"},
    {"full_local": 1}, {"key": "../unchecked.yaml"}, {"revision": ""}, {"adapter": "foreign:host"},
])
def test_rejects_unreviewed_dispatch_before_host_import(tmp_path, monkeypatch, overrides):
    monkeypatch.setattr(execution, "import_module", no_factory)
    shutil.copy(MINIMAL, tmp_path)
    args = (tmp_path, False, "trusted:factory", ("backend",))
    with pytest.raises(StudioError):
        execute(*args, selection(catalog(*args)[0], **overrides))


def test_checks_source_before_factory_and_executes_the_same_snapshot(tmp_path, monkeypatch):
    from examples.minimal.adapters import build_adapters

    local = Path(shutil.copy(MINIMAL, tmp_path))
    args = (tmp_path, False, "trusted:factory", ("backend",))
    old = catalog(*args)[0]
    local.write_bytes(local.read_bytes() + b"\n")
    monkeypatch.setattr(execution, "import_module", no_factory)
    with pytest.raises(StudioError, match="declaration_changed"):
        execute(*args, selection(old))

    def factory():
        # Deliberately change the source after preflight. No reload is allowed.
        local.write_text("invalid")
        return build_adapters()

    current = catalog(*args)[0]
    monkeypatch.setattr(execution, "import_module", lambda _: SimpleNamespace(factory=factory))
    report = execute(*args, selection(current))
    assert report["declaration"] == current["document"]["declaration"]
    assert report["report"]["status"] == "PASSED"


@pytest.mark.parametrize("flow", [False, True])
def test_rejects_replaced_pinned_input_even_after_repin(tmp_path, monkeypatch, flow):
    monkeypatch.setattr(execution, "import_module", no_factory)
    if flow:
        shutil.copytree(ROOT / "examples/flow", tmp_path, dirs_exist_ok=True)
        sidecar = tmp_path / "document_lifecycle.flow.scenarios.json"
        name = "documents.lifecycle"
    else:
        source = ROOT / "examples/documents/scenarios"
        for file in ("permission_sessions.yaml", "permission_sessions.includes.json"):
            shutil.copy(source / file, tmp_path)
        shutil.copytree(source / "shared", tmp_path / "shared")
        sidecar = tmp_path / "permission_sessions.includes.json"
        name = "documents.permission_sessions"
    args = (tmp_path, False, "trusted:factory", ("backend",))
    entry = next(e for e in catalog(*args) if e["name"] == name)
    manifest = json.loads(sidecar.read_text())
    pin = next(iter(manifest["scenarios"].values()))
    child = tmp_path / pin["path"]
    child.write_bytes(child.read_bytes() + b"\n")
    with pytest.raises(StudioError, match="declaration_invalid"):
        execute(*args, selection(entry))
    pin["sha256"] = hashlib.sha256(child.read_bytes()).hexdigest()
    sidecar.write_text(json.dumps(manifest))
    with pytest.raises(StudioError, match="declaration_changed"):
        execute(*args, selection(entry))


def test_flow_inventory_and_contract_are_core_owned():
    entry = catalog(*EXAMPLES)[0]
    assert entry["name"] == "documents.lifecycle"
    doc = execute(*EXAMPLES, selection(entry, target="documents", projection="contract"))
    assert doc["declaration"] == entry["document"]["declaration"]
    assert doc["report"]["status"] == "PASSED"
    for node in doc["report"]["scenarios"]:
        backend, contract = node["domains"]
        assert [backend["projection"], contract["projection"]] == ["backend", "contract"]
        result, = backend["steps"]
        assert result["declared_checks"] == entry["scopes"]["backend"][result["step_id"]]
        assert contract["steps"][0]["checks"][0]["declarations"]


@pytest.mark.parametrize("full", [True, False])
def test_real_fault_and_classified_scalar_disclosure(full):
    entry = catalog(*EXAMPLES)[0]
    doc = execute(*EXAMPLES, selection(entry, target="stale-title", full_local=full))
    assert doc["report"]["status"] == "FAILED"
    first, second, third = (n["domains"][0]["steps"][0] for n in doc["report"]["scenarios"])
    assert [first["status"], second["status"], third["status"]] == ["FAILED", "BLOCKED", "BLOCKED"]
    assert ("Previous title" in json.dumps(doc)) == full
    if full:
        diff, = first["local"]["differences"]
        assert diff["field"] == "title" and diff["value"] == "Previous title"
        assert first["checks"][diff["check_index"]]["ok"] is False


def test_failure_preserved_across_later_success_and_no_target_substitution():
    entry = next(e for e in catalog(*EXAMPLES) if e["name"] == "documents.permission_sessions")
    doc = execute(*EXAMPLES, selection(entry, target="stale-session"))
    assert doc["report"]["status"] == "FAILED"
    last = doc["report"]["domains"][0]["steps"][-2:]
    assert [s["status"] for s in last] == ["FAILED", "PASSED"]
    with pytest.raises(StudioError, match="invalid_selection"):
        execute(*EXAMPLES, selection(entry, target="stale-title"))


def test_yml_grid_is_only_current_catalog_metadata(tmp_path):
    local = tmp_path / "generic.yml"
    local.write_bytes(MINIMAL.read_bytes())
    args = (tmp_path, False, "examples.minimal.adapters:build_adapters", ("backend",))
    entry, = catalog(*args)
    assert entry["grid"] == {"level": "smoke", "module": "minimal"}
    assert "grid" not in entry["document"]["declaration"]
    doc = execute(*args, selection(entry))
    assert "grid" not in doc["declaration"]
    assert "grid" not in catalog(*EXAMPLES)[0]


def test_intermediate_directory_replaced_by_symlink_is_not_discoverable(tmp_path, monkeypatch):
    monkeypatch.setattr(execution, "import_module", no_factory)
    root = tmp_path / "root"
    nested = root / "nested"
    nested.mkdir(parents=True)
    shutil.copy(MINIMAL, nested)
    args = (root, False, "trusted:factory", ("backend",))
    entry, = catalog(*args)
    external = tmp_path / "external"
    nested.rename(external)
    nested.symlink_to(external)
    assert not catalog(*args)
    with pytest.raises(StudioError, match="unknown_entry"):
        execute(*args, selection(entry))


@pytest.mark.parametrize("data,reason", [
    ("scenario: [private_data", "Invalid YAML or UTF-8"),
    ("scenario: private_data\nscenario: private_data", "Duplicate YAML key"),
    ("scenario: private_data\nschema_version: 2", "Expected schema_version 1"),
    ("scenario: private_data\nprivate_data: true", "Invalid or inaccessible declaration"),
])
def test_validation_categories_do_not_expose_source(tmp_path, data, reason):
    (tmp_path / "invalid.yaml").write_text(data)
    entry, = catalog(tmp_path, False, None, ())
    assert entry["error"] == reason
    assert "private_data" not in json.dumps(entry)


def test_host_error_cannot_be_mislabeled_as_preflight_failure(tmp_path, monkeypatch):
    shutil.copy(MINIMAL, tmp_path)
    args = (tmp_path, False, "trusted:factory", ("backend",))
    entry, = catalog(*args)

    def factory():
        raise StudioError("declaration_changed")

    monkeypatch.setattr(execution, "import_module", lambda _: SimpleNamespace(factory=factory))
    with pytest.raises(StudioError, match="execution_failed"):
        execute(*args, selection(entry))
