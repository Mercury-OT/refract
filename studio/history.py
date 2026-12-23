"""Per-project, owner-only run snapshots. Read only files published by Studio."""

from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import stat
import time

from refracto.cli_execution import _directory, _new_output


_ID = re.compile(r"[0-9a-f]{32}")
_METADATA = {"id", "key", "name", "kind", "target", "projection", "profile",
             "started", "elapsed_ms", "status"}


class InvalidReport(ValueError):
    """Unreadable or incompatible local record."""


class ConsentRequired(ValueError):
    """Opening local data requires a new explicit choice."""


def _private(info):
    if info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise PermissionError("private store required")


def _create(folder):
    # Never mkdir through an unverified symlink in an ancestor.
    parent = _directory(folder.parent)
    try:
        try:
            os.mkdir(folder.name, mode=0o700, dir_fd=parent)
        except FileExistsError:
            pass
        info = os.stat(folder.name, dir_fd=parent, follow_symlinks=False)
        if not stat.S_ISDIR(info.st_mode):
            raise PermissionError("private directory required")
        _private(info)
    finally:
        os.close(parent)


def _has_local_data(item):
    if isinstance(item, dict):
        return ("local" in item or "local_parameters" in item
                or any(_has_local_data(v) for v in item.values()))
    return isinstance(item, list) and any(_has_local_data(v) for v in item)


def _validate_node(node, step_ids, projections):
    domains = node["domains"]
    if node["selected"] is False and node["status"] == "NOT_SELECTED" and domains == []:
        return
    if (node["selected"] is not True or type(domains) is not list
            or [d["projection"] for d in domains] != projections):
        raise InvalidReport
    for domain in domains:
        steps = domain["steps"]
        if (type(steps) is not list or (not steps and domain["status"] != "EMPTY")
                or any(type(s["step_id"]) is not str or type(s["checks"]) is not list
                       or type(s["declared_checks"]) is not list for s in steps)):
            raise InvalidReport
        # Contract may aggregate many steps or have no applicable obligations.
        # Execution projections can append synthetic recorder/Flow errors.
        if domain["projection"] != "contract" and [s["step_id"] for s in steps[:len(step_ids)]] != step_ids:
            raise InvalidReport


def _validate_report(doc, projection):
    declaration, report = doc["declaration"], doc["report"]
    if projection not in ("backend", "frontend", "e2e", "contract"):
        raise InvalidReport
    projections = ["backend", "contract"] if projection == "contract" else [projection]
    if doc["profile"] == "default" and _has_local_data(report):
        raise InvalidReport
    flow = doc["kind"] == "flow"
    steps = (declaration["execution"] if flow else declaration)["steps"]
    if type(steps) is not list or not steps:
        raise InvalidReport
    if not flow:
        return _validate_node(report, [s["id"] for s in steps], projections)
    calls, nodes = declaration["scenarios"], report["scenarios"]
    if type(calls) is not list or type(nodes) is not list or len(calls) != len(nodes):
        raise InvalidReport
    expected = []
    for call, node in zip(calls, nodes):
        ids = call["step_ids"]
        if (type(ids) is not list or not ids or node["node_id"] != call["id"]
                or node["scenario_id"] != call["scenario"]):
            raise InvalidReport
        expected.extend((call["id"], call["scenario"], sid) for sid in ids)
        _validate_node(node, ids, projections)
    if [(s["source"]["flow_node_id"], s["source"]["scheduled_scenario_id"], s["id"])
            for s in steps] != expected:
        raise InvalidReport


def _validate(pair, identifier):
    """Keep transport metadata synchronized with the archived core decision."""
    try:
        record, doc = pair["record"], pair["document"]
        kind, profile = doc["kind"], doc["profile"]
        if (type(doc["export_version"]) is not int or doc["export_version"] != 1
                or type(doc["declaration"]["schema_version"]) is not int
                or doc["declaration"]["schema_version"] != 1
                or kind not in ("flow", "scenario") or profile not in ("default", "full-local")
                or set(record) != _METADATA or identifier != record["id"]
                or any(type(record[k]) is not str for k in _METADATA - {"elapsed_ms"})
                or type(record["elapsed_ms"]) is not int
                or record["profile"] != profile or record["kind"] != kind
                or record["status"] != doc["report"]["status"]
                or record["name"] != doc["declaration"][kind]
                or record["name"] != doc["report"][kind + "_id"]
                or (profile == "full-local") != ("warning" in doc)
                or (profile == "full-local") != ("local_parameters" in doc["report"])):
            raise InvalidReport
        _validate_report(doc, record["projection"])
    except (KeyError, TypeError) as exc:
        raise InvalidReport from exc
    return {"record": record, "document": doc}


class History:
    def __init__(self, root, examples, store):
        mode = "examples" if examples else "project"
        self.workspace = hashlib.sha256(os.fsencode(f"{mode}:{root}")).hexdigest()
        if store is None:
            home = Path.home() / ".refracto-studio"
            _create(home)
            store = home / self.workspace
        self.folder = Path(store).absolute()
        _create(self.folder)

    @contextmanager
    def reserve(self, request):
        """Preflight storage before the first possible host side effect."""
        identifier = secrets.token_hex(16)
        destination = self.folder / (identifier + ".json")
        with self._open(), _new_output(str(destination)) as (_, output):
            started = datetime.now(timezone.utc).isoformat()
            timer = time.monotonic()

            def publish(document):
                record = {
                    "id": identifier, "key": request["key"], "target": request["target"],
                    "name": document["declaration"][document["kind"]], "kind": document["kind"],
                    "projection": request["projection"], "started": started,
                    "elapsed_ms": round((time.monotonic() - timer) * 1000),
                    "profile": "full-local" if request["full_local"] else "default",
                    "status": document["report"]["status"],
                }
                pair = _validate({"record": record, "document": document}, identifier)
                json.dump({"workspace": self.workspace, **pair}, output, allow_nan=False)
                return pair

            yield publish

    @contextmanager
    def _open(self):
        directory = _directory(self.folder)
        try:
            _private(os.fstat(directory))
            yield directory
        finally:
            os.close(directory)

    def _read(self, directory, identifier):
        if not _ID.fullmatch(identifier):
            raise InvalidReport
        fd = os.open(identifier + ".json", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
                     dir_fd=directory)
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise InvalidReport
            _private(info)
            pair = json.load(stream)
        if type(pair) is not dict or pair.get("workspace") != self.workspace:
            raise InvalidReport
        return _validate(pair, identifier)

    def open(self, identifier, full_local):
        with self._open() as directory:
            pair = self._read(directory, identifier)
        if pair["record"]["profile"] == "full-local" and full_local is not True:
            raise ConsentRequired
        return pair

    def records(self):
        records = []
        with self._open() as directory:
            for name in os.listdir(directory):
                if name.endswith(".json") and _ID.fullmatch(name[:-5]):
                    try:
                        records.append(self._read(directory, name[:-5])["record"])
                    except (OSError, ValueError, RecursionError):
                        # Never display a partial file or an inferred success.
                        continue
        return sorted(records, key=lambda row: row["started"], reverse=True)
