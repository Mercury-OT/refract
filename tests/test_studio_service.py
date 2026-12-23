"""Operate the loopback API against the repository's in-process sample hosts."""

from contextlib import contextmanager
from copy import deepcopy
from http.client import HTTPConnection
import json
import stat
import sys
import threading

import pytest

from studio.__main__ import main
from studio.history import InvalidReport, _validate
from studio.server import CHECKOUT, create_server


@contextmanager
def serving(directory, **options):
    workspace = options.pop("root", directory)
    with create_server(workspace, store=directory.resolve() / "runs", **options) as app:
        thread = threading.Thread(target=app.serve_forever, kwargs={"poll_interval": 0.02})
        thread.start()
        try:
            yield app
        finally:
            app.shutdown()
            thread.join()


def send(app, path, data=None, *, headers=None):
    connection = HTTPConnection(*app.server_address, timeout=8)
    try:
        method = "GET" if data is None else "POST"
        auth = {} if data is None else {"Origin": app.origin, "X-Studio-Token": app.capability,
                                        "Content-Type": "application/json"}
        body = data if data is None or isinstance(data, bytes) else json.dumps(data)
        connection.request(method, path, body, {**auth, **(headers or {})})
        response = connection.getresponse()
        assert response.getheader("Cache-Control") == "no-store"
        assert response.getheader("Access-Control-Allow-Origin") is None
        raw = response.read()
        value = json.loads(raw) if response.getheader("Content-Type") == "application/json" else raw
        return response.status, value
    finally:
        connection.close()


def request_for(entry, target, projection="backend", *, local=False):
    return {"key": entry["key"], "revision": entry["revision"], "target": target,
            "projection": projection, "full_local": local}


def test_public_files_and_private_api_boundaries(tmp_path):
    with serving(tmp_path, examples=True) as app:
        assert app.server_address[0] == "127.0.0.1"
        status, html = send(app, "/")
        assert status == 200 and app.capability.encode() in html
        assert b"STUDIO_CAPABILITY" not in html
        for path in ("/app.js", "/studio.css", "/logo.png", "/model.js"):
            assert send(app, path)[0] == 200
        assert send(app, "/", headers={"Host": "localhost"})[0] == 403
        for path in ("/api/catalog", "/server.py", "/../README.md", "/history.py", "/runs/"):
            assert send(app, path)[0] == 404
        for key in ("Host", "Origin", "X-Studio-Token"):
            assert send(app, "/api/catalog", {}, headers={key: "other"})[0] == 403
        assert send(app, "/api/catalog", {}, headers={"Content-Type": "text/plain"})[0] == 415
        assert send(app, "/api/run", b"{}" * 8193)[0] == 413
        for payload in (b"[]", b"bad_json", b'{"key":1,"key":2}', {"unknown": True}):
            assert send(app, "/api/catalog", payload)[0] == 400
        assert send(app, "/api/other", {})[0] == 404
        assert send(app, "/api/open", {"id": "../index", "full_local": 1})[0] == 400
        assert send(app, "/api/open", {"id": "../index", "full_local": False})[0] == 404


def test_explicit_run_snapshots_and_local_consent_across_restarts(tmp_path):
    with serving(tmp_path, examples=True) as app:
        status, catalog = send(app, "/api/catalog", {})
        assert status == 200 and not catalog["running"]
        flow = next(e for e in catalog["entries"] if e["name"] == "documents.lifecycle")
        good = request_for(flow, "documents", "contract")
        with app.running:
            assert send(app, "/api/run", good) == (409, {"error": "run_busy"})
            assert send(app, "/api/catalog", {})[1]["running"]
        for key, value in (("target", "other"), ("key", "../read.yaml"), ("projection", "frontend")):
            assert send(app, "/api/run", {**good, key: value})[0] == 409
        assert send(app, "/api/run", {**good, "adapter": "custom"})[0] == 400
        assert send(app, "/api/run", {**good, "full_local": "true"})[0] == 400
        assert send(app, "/api/history", {})[1]["records"] == []
        status, normal = send(app, "/api/run", good)
        assert status == 200
        report = normal["document"]["report"]
        assert report["status"] == normal["record"]["status"] == "PASSED"
        assert normal["document"]["declaration"] == flow["document"]["declaration"]
        assert [node["node_id"] for node in report["scenarios"]] == ["create", "update", "read"]
        assert {d["projection"] for d in report["scenarios"][0]["domains"]} == {"backend", "contract"}
        status, hidden = send(app, "/api/run", request_for(flow, "stale-title"))
        assert status == 200 and hidden["record"]["status"] == "FAILED"
        assert "Previous title" not in json.dumps(hidden)
        status, local = send(app, "/api/run", request_for(flow, "stale-title", local=True))
        assert status == 200 and local["record"]["status"] == "FAILED"
        assert "Previous title" in json.dumps(local) and local["document"]["warning"]
        assert local["record"]["profile"] == "full-local"

    with serving(tmp_path, examples=True) as app:
        _, history = send(app, "/api/history", {})
        assert history["records"] == [x["record"] for x in (local, hidden, normal)]
        assert "Previous title" not in json.dumps(history)
        lookup = {"id": local["record"]["id"], "full_local": False}
        assert send(app, "/api/open", lookup) == (403, {"error": "local_consent_required"})
        assert send(app, "/api/open", {**lookup, "full_local": True}) == (200, local)
        assert send(app, "/api/open", lookup)[0] == 403
        lookup["id"] = normal["record"]["id"]
        assert send(app, "/api/open", lookup) == (200, normal)
        directory = tmp_path / "runs"
        assert stat.S_IMODE(directory.stat().st_mode) == 0o700
        assert len(list(directory.iterdir())) == 3
        for path in directory.iterdir():
            assert stat.S_IMODE(path.stat().st_mode) == 0o600
        path = directory / (lookup["id"] + ".json")
        damaged = json.loads(path.read_bytes())
        damaged["document"]["export_version"] = 999
        path.write_text(json.dumps(damaged))
        assert send(app, "/api/open", lookup)[0] == 404
        assert len(send(app, "/api/history", {})[1]["records"]) == 2
        path.unlink()
        path.symlink_to(directory / (local["record"]["id"] + ".json"))
        assert send(app, "/api/open", lookup)[0] == 404

    with serving(tmp_path) as app:
        assert send(app, "/api/history", {})[1]["records"] == []


@pytest.fixture
def custom(tmp_path, monkeypatch):
    path = tmp_path / "test.yaml"
    path.write_bytes((CHECKOUT / "examples/minimal/scenarios/create_and_delete.yaml").read_bytes())
    (tmp_path / "operator_target.py").write_text("""
import os, time
from examples.minimal.adapters import build_adapters
print("private host diagnostics")
with open(os.environ["STUDIO_MARK"], "a") as f:
    f.write("imported")
def slow():
    time.sleep(600)
def broken():
    raise RuntimeError("private host diagnostics")
def exit_after_import():
    raise SystemExit(13)
def early_exit():
    raise SystemExit(0)
def selection_like_error():
    from studio.execution import StudioError
    raise StudioError("declaration_changed")
""")
    monkeypatch.setenv("PYTHONPATH", str(tmp_path))
    monkeypatch.setenv("STUDIO_MARK", str(tmp_path / "mark"))
    return path


def test_read_only_selection_and_source_change_before_host_load(tmp_path, custom):
    with serving(tmp_path) as app:
        entry, = send(app, "/api/catalog", {})[1]["entries"]
        assert not entry["targets"]
        assert send(app, "/api/run", request_for(entry, "operator"))[0] == 409
    with serving(tmp_path, adapter="operator_target:build_adapters", projections=("backend",)) as app:
        entry, = send(app, "/api/catalog", {})[1]["entries"]
        run = request_for(entry, "operator")
        (tmp_path / "runs").chmod(0o755)
        assert send(app, "/api/run", run) == (500, {"error": "history_write_failed"})
        (tmp_path / "runs").chmod(0o700)
        old = custom.read_bytes()
        custom.write_bytes(old + b"\n")
        assert send(app, "/api/run", run) == (409, {"error": "declaration_changed"})
        assert not (tmp_path / "mark").exists()
        custom.write_bytes(old)
        status, result = send(app, "/api/run", run)
        assert status == 200 and result["record"]["status"] == "PASSED"
        assert (tmp_path / "mark").read_text() == "imported"
        assert "private host diagnostics" not in json.dumps(result)
        custom.unlink()
        assert send(app, "/api/open", {"id": result["record"]["id"], "full_local": False}) == (200, result)


@pytest.mark.parametrize("factory,status,error", [
    ("slow", 504, "execution_timeout"), ("broken", 500, "execution_failed"),
    ("exit_after_import", 500, "execution_failed"), ("early_exit", 500, "execution_failed"),
    ("selection_like_error", 500, "execution_failed"),
])
def test_bounded_worker_errors_never_publish_partial_reports(tmp_path, custom, factory, status, error):
    with serving(tmp_path, adapter="operator_target:" + factory, projections=("backend",), timeout=2) as app:
        entry, = send(app, "/api/catalog", {})[1]["entries"]
        assert send(app, "/api/run", request_for(entry, "operator")) == (status, {"error": error})
        assert not app.running.locked()
        assert list((tmp_path / "runs").iterdir()) == []
        assert (tmp_path / "mark").read_text() == "imported"


def test_private_store_refuses_symlinks_and_non_private_directories(tmp_path):
    folder = tmp_path.resolve() / "runs"
    folder.mkdir(mode=0o700)
    folder.chmod(0o755)
    with pytest.raises(OSError):
        create_server(tmp_path, store=folder)
    link = tmp_path.resolve() / "alias"
    link.symlink_to(folder)
    with pytest.raises(OSError):
        create_server(tmp_path, store=link / "new")
    assert not (folder / "new").exists()
    with pytest.raises(ValueError):
        create_server(link, store=tmp_path.resolve() / "new")


@pytest.mark.parametrize("options", [
    [], ["--examples", "--adapter", "test:build"], ["--project", ".", "--projection", "backend"],
    ["--project", ".", "--adapter", "module:build"],
    ["--project", ".", "--adapter", "module:build", "--projection", "contract"],
    ["--project", ".", "--adapter", "module:bad()", "--projection", "backend"],
])
def test_cli_only_uses_explicit_host_choices(options, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["studio", *options])
    with pytest.raises(SystemExit) as error:
        main()
    assert error.value.code == 2


def test_damaged_snapshots_cannot_cross_profiles_or_disagree_with_their_source(tmp_path):
    with serving(tmp_path, examples=True) as app:
        entries = send(app, "/api/catalog", {})[1]["entries"]
        flow = next(x for x in entries if x["name"] == "documents.lifecycle")
        single = next(x for x in entries if x["name"] == "minimal.create_and_delete")
        _, local = send(app, "/api/run", request_for(flow, "stale-title", local=True))
        assert "Previous title" in json.dumps(local)
        _, default = send(app, "/api/run", request_for(flow, "stale-title"))
        _, scenario = send(app, "/api/run", request_for(single, "minimal", "contract"))

        def reject(original, change):
            identifier = original["record"]["id"]
            path = tmp_path / "runs" / (identifier + ".json")
            damaged = deepcopy(original)
            change(damaged["document"], damaged["record"])
            stored = json.loads(path.read_text())
            stored.update(damaged)
            path.write_text(json.dumps(stored))
            lookup = {"id": identifier, "full_local": False}
            assert send(app, "/api/open", lookup) == (404, {"error": "invalid_report"})
            _, history = send(app, "/api/history", {})
            assert identifier not in [row["id"] for row in history["records"]]
            with pytest.raises(InvalidReport):
                _validate(damaged, identifier)

        reject(default, lambda d, r: d["report"].update(scenarios=local["document"]["report"]["scenarios"]))
        reject(default, lambda d, r: d["report"].pop("scenarios"))
        reject(default, lambda d, r: d["report"]["scenarios"].pop())
        reject(default, lambda d, r: d["report"]["scenarios"][1].update(scenario_id="wrong"))
        reject(default, lambda d, r: d["declaration"]["scenarios"][1].update(id="wrong"))
        reject(default, lambda d, r: d["declaration"]["execution"]["steps"].pop())
        reject(default, lambda d, r: d["report"]["scenarios"][1]["domains"][0].update(projection="e2e"))
        reject(default, lambda d, r: d["report"]["scenarios"][1]["domains"][0]["steps"].clear())
        reject(default, lambda d, r: r.update(projection="e2e"))
        reject(scenario, lambda d, r: d["report"].pop("domains"))
        reject(scenario, lambda d, r: d["report"]["domains"].pop())
        reject(scenario, lambda d, r: d["report"]["domains"][0]["steps"][0].update(local={}))
        reject(scenario, lambda d, r: d["report"]["domains"][1].update(projection="backend"))
        reject(scenario, lambda d, r: d["report"]["domains"][1]["steps"].clear())
