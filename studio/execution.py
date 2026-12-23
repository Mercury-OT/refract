"""Discover local declarations and dispatch reviewed selections to core."""

from contextlib import nullcontext
import hashlib
from importlib import import_module
import json
import os
from pathlib import Path

from refracto.declaration.loader import DeclarationError, _decode_document, load_flow, load_scenario
from refracto.exporting import _declaration_document, _public, _run_document
from refracto.inventory import declared
from studio.sample_hosts import EXAMPLES, TARGETS, sample_host


PROJECTIONS = ("e2e", "frontend", "backend", "contract")
_INVALID = "Invalid or inaccessible declaration"
# Match only known loader messages. Diagnostics outside this list can contain
# untrusted authored text, file paths, or values.
_DIAGNOSTICS = {
    "write_flow requires a directly scheduled Flow Scenario": "Requires a scheduled Flow",
    "from_flow requires a scheduled Flow context": "Requires a scheduled Flow",
    "invalid YAML or UTF-8 declaration": "Invalid YAML or UTF-8",
    "duplicate mapping key": "Duplicate YAML key",
    "YAML aliases are not supported": "Unsupported YAML alias",
    "schema_version must be integer 1; old declarations are unsupported": "Expected schema_version 1",
    "Flow schema_version must be integer 1": "Expected schema_version 1",
    "steps must be a non-empty list": "Missing or invalid steps",
    "Scenario must contain at least one effective assertion": "Missing effective assertion",
    "Flow sidecar must be a regular local file, not a symlink": "Missing or invalid Flow manifest",
    "include sidecar must be a regular local file, not a symlink": "Missing or invalid include manifest",
    "Flow dependency fingerprint mismatch": "Flow dependency has changed",
    "dependency fingerprint mismatch": "Included Scenario has changed",
    "include sidecar fingerprint mismatch": "Include manifest has changed",
}


class StudioError(ValueError):
    """Fixed service error categories, never loader or adapter diagnostics."""


def _entries(root, examples):
    if examples:
        checkout = Path(__file__).resolve().parents[1]
        for key in EXAMPLES:
            path = checkout / key
            if not any(p.is_symlink() for p in reversed(path.parents) if p.is_relative_to(checkout)):
                yield key, path
        return

    if root.is_symlink() or not root.is_dir():
        raise StudioError("unknown_entry")
    for directory, folders, files in os.walk(root, followlinks=False):
        folders[:] = sorted(name for name in folders
                            if not name.startswith(".") and name not in {"node_modules", "venv"}
                            and not (Path(directory) / name).is_symlink())
        for name in sorted(files):
            path = Path(directory) / name
            if path.suffix.lower() in {".yaml", ".yml"} and not name.startswith("."):
                if not path.is_symlink() and path.is_file():
                    yield path.relative_to(root).as_posix(), path


def _targets(key, examples, adapter, projections):
    if examples:
        return [{"id": target, "label": TARGETS[target][0], "projections": list(TARGETS[target][1])}
                for target in EXAMPLES[key]]
    if not adapter:
        return []
    options = [p for p in PROJECTIONS if p in projections and (p != "contract" or "backend" in projections)]
    return [{"id": "operator", "label": "Configured adapter", "projections": options}]


def _scopes(scenario):
    return {projection: {
        step.id: [dict(step_id=item.step_id, point=item.point, index=item.index, check=item.check)
                  for item in declared(step, projection)]
        for step in scenario.steps
    } for projection in PROJECTIONS}


def _inspect(key, path, examples, adapter, projections):
    # The hints below only choose a core loader. An execution always uses
    # that loader's verified plan, including any pinned inputs and files.
    entry = dict(key=key, name=path.stem, revision="", error=None, scopes={}, targets=[],
                 document=None, kind="flow" if path.stem.endswith(".flow") else "scenario")
    try:
        if path.is_symlink() or not path.is_file():
            raise StudioError("declaration_invalid")
        hint = _decode_document(path.read_bytes())
        flow = type(hint) is dict and "flow" in hint
        entry["kind"] = "flow" if flow else "scenario"
        plan = load_flow(path) if flow else load_scenario(path)
        document = _declaration_document(plan)
        # Include the complete pinned source identities, even when public
        # exports intentionally omit parts of the wiring or redact literals.
        sources = plan.source_pins if flow else (plan.source_sha256, plan.include_dependencies)
        digest = hashlib.sha256(json.dumps([key, sources], sort_keys=True).encode())
        if not flow and plan.include_dependencies:
            sidecar = path.with_suffix(".includes.json")
            if sidecar.is_symlink() or not sidecar.is_file():
                raise StudioError("declaration_invalid")
            digest.update(sidecar.read_bytes())
        # Catalog-only metadata from this same validated plan. A historical
        # document cannot borrow grid labels from a different source revision.
        if not flow and _public(plan, "grid")["grid"] is not None:
            entry["grid"] = _public(plan.grid, "level", "module")
        entry.update(name=plan.id, revision=digest.hexdigest(), document=document,
                     scopes=_scopes(plan.scenario if flow else plan),
                     targets=_targets(key, examples, adapter, projections))
        return entry, plan
    except Exception as exc:
        # Some syntax diagnostics contain user data. Never forward them.
        entry["error"] = (_DIAGNOSTICS.get(str(exc), _INVALID)
                          if isinstance(exc, DeclarationError) else _INVALID)
        return entry, None


def catalog(root: Path, examples: bool, adapter: str | None, projections: tuple[str, ...]) -> list[dict]:
    return [_inspect(key, path, examples, adapter, projections)[0]
            for key, path in _entries(root, examples)]


def _operator_host(adapter):
    module, _, factory = adapter.partition(":")
    return getattr(import_module(module), factory)()


def execute(root: Path, examples: bool, adapter: str | None, projections: tuple[str, ...],
            request: dict) -> dict:
    fields = {"key", "revision", "target", "projection"}
    if (type(request) is not dict or set(request) != fields | {"full_local"}
            or type(request["full_local"]) is not bool
            or any(type(request[name]) is not str for name in fields)):
        raise StudioError("invalid_selection")
    key, target, projection = request["key"], request["target"], request["projection"]
    # Enumerate the same names as the catalog. Never join a client path to root.
    path = next((path for name, path in _entries(root, examples) if name == key), None)
    if path is None:
        raise StudioError("unknown_entry")
    entry, plan = _inspect(key, path, examples, adapter, projections)
    if plan is None:
        raise StudioError("declaration_invalid")
    if entry["revision"] != request["revision"]:
        raise StudioError("declaration_changed")
    if not any(t["id"] == target and projection in t["projections"] for t in entry["targets"]):
        raise StudioError("invalid_selection")

    selected = ("backend", "contract") if projection == "contract" else (projection,)
    try:
        host = sample_host(target, projection) if examples else nullcontext(_operator_host(adapter))
        with host as bundle:
            return _run_document(plan, bundle, projections=selected, full_local=request["full_local"])
    except StudioError:
        # Only preflight errors can establish that a target was never called.
        raise StudioError("execution_failed") from None
