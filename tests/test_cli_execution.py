"""Exercise explicit execution through a separate interpreter and a synthetic host."""
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from tests.test_flow_runtime import flow_path, request, scenario


ROOT = Path(__file__).resolve().parents[1]
MARKER = "private-synthetic-value"
HOST = "synthetic_runtime.host:build"
HOST_SOURCE = """
import os
from pathlib import Path
from tests.test_flow_runtime import adapters
from tests.fakes import FakeApi


def mark(event):
    with Path('events').open('a') as stream:
        stream.write(event + '\\n')


mark('import')


class Api(FakeApi):
    def send(self, spec, session):
        mark('send')
        if os.environ.get('FIXED') and spec.body['at'] != os.environ['FIXED']:
            raise ValueError('fixed time not used')
        if os.environ.get('RACE'):
            Path('taken.json').write_text('concurrent writer')
        return super().send(spec, session)


def build():
    mark('factory')
    if os.environ.get('REPLACE'):
        Path(os.environ['REPLACE']).write_text('invalid declaration')
    if os.environ.get('BROKEN'):
        raise ValueError('private-synthetic-value')
    return adapters(api=Api())


def broken():
    return object()


def classified():
    from refracto.exporting import ExecutionHost
    from refracto.disclosure import ExportFields
    return ExecutionHost(build(), fields=ExportFields(parameters=frozenset({"base"})))


def early_exit():
    raise SystemExit(0)


def mock():
    from refracto.exporting import ExecutionHost
    from tests.ui_support import ScriptedUi
    host = adapters(api=Api())
    host.ui = ScriptedUi(count=1)
    return ExecutionHost(host, mock_plan=host.ui.plan())
"""


@pytest.fixture
def cli(tmp_path):
    site = tmp_path / "packages"
    module = site / "synthetic_runtime"
    module.mkdir(parents=True)
    (module / "__init__.py").write_text("")
    (module / "host.py").write_text(HOST_SOURCE)
    (tmp_path / "source.yaml").write_text(json.dumps(scenario("records", [request("create")])))

    def invoke(*args, **environment):
        env = dict(os.environ, PYTHONPATH=os.pathsep.join((str(site), str(ROOT))), **environment)
        process = subprocess.run([sys.executable, "-m", "refracto", *args], cwd=tmp_path,
                                 env=env, capture_output=True, text=True, timeout=30)
        assert MARKER not in process.stderr + process.stdout
        assert "Traceback" not in process.stderr and "{" not in process.stdout
        return process
    return invoke


def run_args(flow=False):
    return ["run-flow" if flow else "run", "flow.yaml" if flow else "source.yaml",
            "--adapter", HOST, "--projection", "backend"]


@pytest.mark.parametrize("flow", [False, True])
def test_export_without_execution_and_exact_run_snapshot(tmp_path, cli, flow):
    if flow:
        flow_path(tmp_path, [scenario("records", [request("create")])], repeat=["records", "records"])
    args = run_args(flow)
    first = cli("validate-flow" if flow else "validate", args[1], "--export", "decl.json")
    assert first.returncode == 0, first.stderr
    declaration = json.loads((tmp_path / "decl.json").read_bytes())
    assert "report" not in declaration and not (tmp_path / "events").exists()
    assert declaration["export_version"] == 1 and declaration["profile"] == "default"
    if flow:
        args += ["--projection", "contract"]
    result = cli(*args, "--output", "run.json", REPLACE=args[1])
    assert result.returncode == 0, result.stderr
    assert "PASSED" in result.stdout and "run.json" in result.stdout
    exported = json.loads((tmp_path / "run.json").read_bytes())
    assert exported["declaration"] == declaration["declaration"]
    assert exported["report"]["status"] == "PASSED"
    assert (tmp_path / "events").read_text().splitlines() == ["import", "factory", "send"] + ["send"] * flow
    nodes = exported["report"]["scenarios"] if flow else [exported["report"]]
    assert len(nodes) == (2 if flow else 1)
    for node in nodes:
        assert [d["projection"] for d in node["domains"]] == (["backend", "contract"] if flow else ["backend"])
    assert exported["kind"] == ("flow" if flow else "scenario")
    assert "warning" not in exported and "private-synthetic-value" not in str(exported)
    if os.name == "posix":
        for filename in ("decl.json", "run.json"):
            assert (tmp_path / filename).stat().st_mode & 0o777 == 0o600


def test_local_profile_requires_explicit_flag_each_time(tmp_path, cli):
    for flags in (["--full-local"], []):
        result = cli(*run_args(), *flags, REFRACTO_FULL_LOCAL="1")
        assert result.returncode == 0, result.stderr
        assert ".refracto-reports/" in result.stdout
    paths = list((tmp_path / ".refracto-reports").iterdir())
    profiles = {item["profile"]: item for item in (json.loads(path.read_bytes()) for path in paths)}
    assert len(paths) == 2 and set(profiles) == {"default", "full-local"}
    assert profiles["full-local"]["warning"] and "warning" not in profiles["default"]
    if os.name == "posix":
        assert all(path.stat().st_mode & 0o777 == 0o600 for path in paths)


@pytest.mark.parametrize("args", [
    ["run", "source.yaml", "--adapter", HOST],
    ["run", "source.yaml", "--projection", "backend"],
    ["run", "source.yaml", "--adapter", HOST, "--projection", "contract"],
    run_args() + ["--projection", "backend"],
    run_args() + ["--projection", MARKER],
    run_args() + ["--run-time", MARKER],
    run_args() + ["--adapter", MARKER],
    run_args() + ["--full"],
    run_args() + ["--unknown", MARKER],
    run_args() + ["--output", "a", "--output", "b"],
    run_args() + ["--output", "missing/."],
    ["validate", "source.yaml", "--export", "decl.json", "--expand"],
    ["validate", "source.yaml", "--export", "decl.json", "--full-local"],
    ["validate-flow", "source.yaml", "--export", "decl.json", "--adapter", HOST],
    *[["run", "source.yaml", "--projection", "backend", "--adapter", invalid]
      for invalid in ["/tmp/host.py:build", ".relative:build", HOST + "()", HOST + ".method",
                      HOST + ":extra", MARKER]],
])
def test_invalid_selection_never_imports_the_host(tmp_path, cli, args):
    result = cli(*args)
    assert result.returncode == 2 and not result.stdout
    assert not (tmp_path / "events").exists() and not list(tmp_path.rglob("*.json"))


def test_nonpassing_report_is_saved_and_strict(tmp_path, cli):
    raw = scenario("records", [request("create", response=[{"check": "has", "field": MARKER}])])
    (tmp_path / "source.yaml").write_text(json.dumps(raw))
    result = cli(*run_args(), "--output", "failed.json", "--run-time", "2026-01-02T03:04:05.006Z")
    assert result.returncode == 1 and "FAILED" in result.stdout
    assert json.loads((tmp_path / "failed.json").read_bytes())["report"]["status"] == "FAILED"


@pytest.mark.parametrize("kind", ["factory", "factory_return", "early_exit", "missing_module", "bad_source", "missing_source"])
def test_invocation_failure_prints_no_external_values_or_partial_results(tmp_path, cli, kind):
    args = run_args()
    if kind == "factory_return":
        args[3] = HOST.replace(":build", ":broken")
    elif kind == "early_exit":
        args[3] = HOST.replace(":build", ":early_exit")
    elif kind == "missing_module":
        args[3] = "missing_host:build"
    elif kind == "bad_source":
        (tmp_path / "source.yaml").write_text("bad: " + MARKER)
    elif kind == "missing_source":
        args[1] = MARKER
    result = cli(*args, "--output", "failure.json", BROKEN="1" if kind == "factory" else "")
    assert result.returncode == 2 and not result.stdout
    assert not list(tmp_path.glob("*.json")) and not list(tmp_path.glob("*.tmp"))
    if kind in {"bad_source", "missing_source"}:
        assert not (tmp_path / "events").exists()


@pytest.mark.parametrize("shape", ["existing", "dangling", "symlink", "ancestor", "default", "missing_parent"])
def test_invalid_destination_stops_before_import_or_request(tmp_path, cli, shape):
    existing = tmp_path / "existing"
    existing.write_text("keep")
    dest = tmp_path / "report"
    if shape == "existing":
        dest = existing
    elif shape == "dangling":
        dest.symlink_to(tmp_path / "missing")
    elif shape == "symlink":
        dest.symlink_to(existing)
    elif shape in {"ancestor", "default"}:
        link = tmp_path / ".refracto-reports"
        link.symlink_to(tmp_path, target_is_directory=True)
        dest = link / "nested"
    else:
        dest = tmp_path / "missing" / "nested"
    flags = [] if shape == "default" else ["--output", str(dest)]
    result = cli(*run_args(), *flags)
    assert result.returncode == 2 and not result.stdout
    assert existing.read_text() == "keep"
    assert not (tmp_path / "events").exists() and not (tmp_path / "nested").exists()


def test_publication_loses_a_race_without_repeating_work_or_overwriting(tmp_path, cli):
    result = cli(*run_args(), "--output", "taken.json", RACE="1")
    assert result.returncode == 2 and not result.stdout
    assert (tmp_path / "taken.json").read_text() == "concurrent writer"
    assert not list(tmp_path.glob("*.tmp"))
    assert (tmp_path / "events").read_text().splitlines() == ["import", "factory", "send"]


def test_host_cannot_be_supplied_beside_the_declaration(tmp_path, cli):
    source = tmp_path / "declarations"
    source.mkdir()
    (source / "sibling_host.py").write_text(HOST_SOURCE)
    (tmp_path / "source.yaml").rename(source / "source.yaml")
    result = cli("run", "declarations/source.yaml", "--adapter", "sibling_host:build",
                 "--projection", "backend")
    assert result.returncode == 2 and not (tmp_path / "events").exists()


def test_host_choice_cannot_come_from_yaml(tmp_path, cli):
    path = tmp_path / "source.yaml"
    raw = json.loads(path.read_bytes())
    raw["adapter"] = HOST
    path.write_text(json.dumps(raw))
    result = cli(*run_args())
    assert result.returncode == 2 and not (tmp_path / "events").exists()


def test_mock_host_configuration_reaches_only_selected_projection(tmp_path, cli):
    from tests.test_flow_ui import click
    (tmp_path / "source.yaml").write_text(json.dumps(scenario("items", [click("submit")])))
    result = cli("run", "source.yaml", "--projection", "frontend", "--adapter",
                 HOST.replace(":build", ":mock"), "--output", "mock.json")
    assert result.returncode == 0, result.stderr
    report = json.loads((tmp_path / "mock.json").read_bytes())["report"]
    assert [d["projection"] for d in report["domains"]] == ["frontend"]
    assert (tmp_path / "events").read_text().splitlines() == ["import"]


def test_fixed_time_applies_once_and_is_not_exported_by_default(tmp_path, cli):
    fixed = "2026-04-05T06:07:08.009Z"
    raw = scenario("records", [request("create", body={"at": {"from_parameter": "base"}})],
                   parameters={"base": {"from_run": "time"}})
    (tmp_path / "source.yaml").write_text(json.dumps(raw))
    result = cli(*run_args(), "--output", "run.json", "--run-time", fixed, FIXED=fixed)
    assert result.returncode == 0, result.stderr
    assert fixed not in (tmp_path / "run.json").read_text() + result.stdout + result.stderr
    assert (tmp_path / "events").read_text().splitlines() == ["import", "factory", "send"]


def test_serialization_failure_cleans_up_before_publication(tmp_path, capsys, monkeypatch):
    from refracto import cli, exporting

    source = tmp_path / "sample.yaml"
    source.write_text(json.dumps(scenario("records", [request("create")])))
    target = tmp_path / "sample.json"
    monkeypatch.setattr(exporting, "_declaration_document", lambda plan: {"test": [MARKER, float("inf")]})
    assert cli.main(["validate", str(source), "--export", str(target)]) == 2
    captured = capsys.readouterr()
    assert not target.exists() and not list(tmp_path.glob("*.tmp"))
    assert not captured.out and MARKER not in captured.err


@pytest.mark.parametrize("command", ["validate", "validate-flow"])
def test_invalid_declaration_export_does_not_echo_source_or_input_path(tmp_path, cli, command):
    (tmp_path / MARKER).write_text("scenario: {malformed: [" + MARKER)
    result = cli(command, MARKER, "--export", "absent.json")
    assert result.returncode == 2 and not result.stdout
    assert not (tmp_path / "absent.json").exists()


def test_approved_runtime_field_still_needs_command_line_opt_in(tmp_path, cli):
    raw = scenario("records", [request("create", body={"at": {"from_parameter": "base"}})],
                   parameters={"base": MARKER})
    (tmp_path / "source.yaml").write_text(json.dumps(raw))
    args = run_args()
    args[3] = HOST.replace(":build", ":classified")
    for filename, flags in [("private.json", ["--full-local"]), ("safe.json", [])]:
        result = cli(*args, "--output", filename, *flags, REFRACTO_FULL_LOCAL="1")
        assert result.returncode == 0, result.stderr
        assert (MARKER in (tmp_path / filename).read_text()) == bool(flags)


@pytest.mark.parametrize("shape", ["file", "symlink"])
def test_substituted_temp_is_neither_published_nor_deleted(tmp_path, shape):
    from refracto.cli_execution import _new_output

    destination = tmp_path / "decl.json"
    other = tmp_path / "other"
    other.write_text("unrelated")
    with pytest.raises(OSError):
        with _new_output(str(destination)) as (_, output):
            output.write(MARKER)
            temporary, = tmp_path.glob("*.tmp")
            temporary.unlink()
            if shape == "symlink":
                temporary.symlink_to(other)
            else:
                temporary.write_text("unrelated")
    assert not os.path.lexists(destination)
    assert temporary.read_text() == other.read_text() == "unrelated"
    assert temporary.is_symlink() == (shape == "symlink")


def test_raced_destination_never_signals_success_or_deletes_another_writer(tmp_path, monkeypatch):
    from refracto.cli_execution import _new_output

    destination = tmp_path / "decl.json"
    original_link = os.link

    def replace_destination(*args, **kwargs):
        original_link(*args, **kwargs)
        destination.unlink()
        destination.write_text("another writer")

    monkeypatch.setattr(os, "link", replace_destination)
    with pytest.raises(OSError):
        with _new_output(str(destination)) as (_, output):
            output.write(MARKER)
    assert destination.read_text() == "another writer"
    assert not list(tmp_path.glob("*.tmp"))
