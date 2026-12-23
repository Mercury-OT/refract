"""Exercise Studio's actual loopback service and exported decisions in Chromium."""
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import shutil
from threading import Thread

import pytest
import yaml
from playwright.sync_api import expect, sync_playwright

from studio.server import create_server


ROOT = Path(__file__).resolve().parents[2]
SCENARIO = "examples/minimal/scenarios/create_and_delete.yaml"
CREATE = '.node[data-id="create"]'


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as driver:
        with driver.chromium.launch(headless=True) as chromium:
            yield chromium


@contextmanager
def workspace(browser, root, store, **options):
    errors = []
    with create_server(root.resolve(), store=store.resolve(), **options) as server:
        origin = f"http://127.0.0.1:{server.server_port}/"
        thread = Thread(target=server.serve_forever, args=(0.05,), daemon=True)
        thread.start()
        try:
            with browser.new_context(viewport={"width": 1560, "height": 960}) as context:
                tab = context.new_page()
                tab.on("pageerror", lambda err: errors.append(err))
                tab.on("request", lambda req: errors.append("external") if not req.url.startswith(origin) else None)
                tab.goto(origin)
                expect(tab.locator(".node").first).to_be_visible()
                yield tab
        finally:
            server.shutdown()
            thread.join(timeout=5)
        assert not thread.is_alive()
    assert not errors


@pytest.fixture
def page(tmp_path, browser):
    with workspace(browser, ROOT, tmp_path / "history", examples=True) as tab:
        yield tab


def select(page, key):
    page.locator(f'#catalog button[data-key="{key}"]').click()
    expect(page.locator('#catalog button[data-key][aria-current=true]')).to_have_attribute("data-key", key)


def run(page, target, *, projection="backend", full=False):
    page.locator(f"#modes [data-projection={projection}]").click()
    page.locator("#run").click()
    box = page.locator("#confirm")
    expect(box).to_be_visible()
    if projection == "contract":
        expect(box).to_contain_text("Backend")
    page.locator("#target").select_option(target)
    expect(page.locator("#full-local")).not_to_be_checked()
    if full:
        page.locator("#full-local").check()
    with page.expect_response("**/api/run") as call:
        page.locator("#start").click()
    assert call.value.ok
    doc = call.value.json()["document"]
    expect(page.locator("#result")).to_have_attribute("data-status", doc["report"]["status"])
    return doc


def observe_runs(page):
    requests = []
    page.on("request", lambda r: requests.append(r.url) if r.url.endswith("/api/run") else None)
    return requests


def test_browsing_and_switching_projection_do_not_run_the_target(page):
    requests = observe_runs(page)
    modes = page.locator("#modes [data-projection]")
    assert [button.get_attribute("data-projection") for button in modes.all()] == [
        "e2e", "frontend", "backend", "contract"]
    assert [card.get_attribute("data-id") for card in page.locator(".node").all()] == [
        "create", "update", "read"]
    page.locator("#modes [data-projection=frontend]").click()
    expect(page.locator("#run")).to_be_disabled()
    page.locator("#modes [data-projection=backend]").click()
    expect(page.locator("#run")).to_be_enabled()
    page.locator("#steps-all").click()
    expect(page.locator(".step:visible")).to_have_count(0)
    page.locator(f"{CREATE} .steps-toggle").click()
    expect(page.locator('.step[data-step="create/submit"]')).to_be_visible()
    expect(page.locator(".step:visible")).to_have_count(1)
    scale = page.locator("#scale")
    before = scale.inner_text()
    page.locator("#plus").click()
    expect(scale).not_to_have_text(before)
    page.locator("#fit").click()
    expect(scale).to_have_text(before)
    panel = page.locator("#panel")
    height = panel.bounding_box()["height"]
    panel.locator("[data-resize=bottom]").press("ArrowUp")
    assert panel.bounding_box()["height"] > height
    page.locator("#theme").click()
    expect(page.locator("html")).to_have_attribute("data-theme", "light")
    select(page, SCENARIO)
    expect(page.locator(".node")).to_have_count(1)
    assert not requests
    doc = run(page, "minimal")
    assert doc["report"]["status"] == "PASSED"
    assert len(requests) == 1


def open_issues(page):
    toggle = page.locator(".issues-toggle").first
    if toggle.get_attribute("aria-expanded") == "false":
        toggle.click()
    return page.locator(".issue")


def test_failed_declaration_position_and_blocked_consumers(page):
    doc = run(page, "stale-title")
    assert doc["profile"] == "default"
    assert doc["report"]["status"] == "FAILED"
    first = doc["report"]["scenarios"][0]["domains"][0]["steps"][0]
    assert [(check["check"], check["ok"]) for check in first["checks"][-2:]] == [
        ("field_equals", False), ("field_equals", True)]
    expect(page.locator("#local-warning")).not_to_be_visible()
    page.locator("#run-log").click()
    for step in ("update/submit", "read/fetch"):
        expect(page.locator(f'.trace[data-step="{step}"][data-status=BLOCKED]')).to_be_visible()
    page.locator('.trace[data-step="read/fetch"]').click()
    blocker = page.locator("#inspector .blocker")
    expect(blocker).to_have_attribute("data-blocker", "create/submit")
    blocker.click()
    expect(page.locator(f"{CREATE} .step")).to_have_attribute("aria-pressed", "true")
    issue = open_issues(page)
    expect(issue).to_have_count(1)
    expect(issue).to_contain_text("title")
    expect(issue).not_to_contain_text("content")
    issue.click()
    details = page.locator("#inspector .check-body:visible").first
    expect(details).to_contain_text("response [2]")
    expect(details).to_contain_text("flow.title")
    expect(details).to_contain_text("Not exported")
    expect(page.locator("body")).not_to_contain_text("Previous title")
    page.locator("#issues-all").click()
    expect(issue).not_to_be_visible()
    page.locator(f"{CREATE} .issues-toggle").click()
    expect(issue).to_be_visible()


def test_contract_group_does_not_imply_individual_assertion_failures(page):
    requests = observe_runs(page)
    doc = run(page, "stale-title", projection="contract")
    domains = doc["report"]["scenarios"][0]["domains"]
    assert {d["projection"] for d in domains} == {"backend", "contract"}
    assert doc["report"]["status"] == "FAILED"
    issue = open_issues(page)
    expect(issue).to_contain_text("diff")
    expect(issue).not_to_contain_text("field_equals")
    issue.click()
    expect(page.locator("#inspector")).to_contain_text("Group only")
    field = page.locator("#inspector .check-toggle").filter(has_text="title")
    expect(field.locator(".badge")).to_have_count(0)
    field.click()
    expect(page.locator("#inspector")).to_contain_text("No individual verdict")
    page.locator("#modes [data-projection=backend]").click()
    expect(issue).to_contain_text("field_equals")
    assert len(requests) == 1


def test_local_disclosure_needs_new_consent_on_replay_and_restores_selection(page):
    doc = run(page, "stale-title", full=True)
    assert doc["profile"] == "full-local"
    warning = page.locator("#local-warning")
    expect(warning).to_be_visible()
    page.reload()
    select(page, SCENARIO)
    page.locator("#history").click()
    opens = []
    page.on("request", lambda r: opens.append(r.url) if r.url.endswith("/api/open") else None)
    page.locator(".record[data-status=FAILED]").click()
    expect(page.locator("#consent")).to_be_visible()
    expect(page.locator("body")).not_to_contain_text("Previous title")
    assert not opens
    page.locator("#reveal").click()
    expect(warning).to_be_visible()
    assert len(opens) == 1
    expect(page.locator("#run")).not_to_be_visible()
    expect(page.locator(".record[data-status=FAILED]")).to_be_visible()
    open_issues(page).click()
    title = page.locator("#inspector .check-toggle").filter(has_text="title")
    content = page.locator("#inspector .check-toggle").filter(has_text="content")
    expect(title).to_have_attribute("aria-expanded", "true")
    expect(content).to_have_attribute("aria-expanded", "false")
    content.click()
    expect(title).to_have_attribute("aria-expanded", "true")
    expect(content).to_have_attribute("aria-expanded", "true")
    expect(page.locator("#inspector")).to_contain_text("Previous title")
    expect(warning).to_be_visible()
    page.locator("#back").click()
    expect(warning).not_to_be_visible()
    expect(page.locator("body")).not_to_contain_text("Previous title")
    expect(page.locator('#catalog button[data-key][aria-current=true]')).to_have_attribute("data-key", SCENARIO)
    page.locator("#run").click()
    expect(page.locator("#full-local")).not_to_be_checked()


def test_same_path_new_declaration_does_not_change_history(browser, tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    path = project / "sample.yaml"
    source = (ROOT / SCENARIO).read_text()
    altered = yaml.safe_load(source)
    literal = "older <em>title</em>"
    altered["steps"][0]["expect"]["response"][2]["value"] = literal
    path.write_text(yaml.safe_dump(altered))
    with workspace(browser, project, tmp_path / "runs", adapter="examples.minimal.adapters:build_adapters",
                   projections=("backend",)) as tab:
        assert run(tab, "operator")["report"]["status"] == "FAILED"
        path.write_text(source)
        tab.reload()
        assert run(tab, "operator")["report"]["status"] == "PASSED"
        tab.locator("#history").click()
        tab.locator(".record[data-status=FAILED]").click()
        expect(tab.locator("#back")).to_be_visible()
        open_issues(tab).click()
        expect(tab.locator("#inspector")).to_contain_text(literal)
        expect(tab.locator("#inspector em").filter(has_text="title")).to_have_count(0)
        tab.locator("#back").click()
        expect(tab.locator("body")).not_to_contain_text(literal)


@pytest.mark.parametrize("key,target,mode", [
    ("examples/browser_flow/browser.flow.yaml", "browser", "e2e"),
    ("examples/ui_hover_menu/scenario.yaml", "records", "frontend"),
])
def test_browser_examples_run_from_the_selected_projection(page, key, target, mode):
    select(page, key)
    if mode == "e2e":
        check_flow_parameters(page)
    report = run(page, target, projection=mode)["report"]
    expect(page.locator("#result")).to_contain_text("PASSED")
    nodes = report.get("scenarios", [report])
    assert len(nodes) == (3 if mode == "e2e" else 1)
    expect(page.locator(".node[data-status=PASSED]")).to_have_count(len(nodes))
    page.locator("#run-log").click()
    for node in nodes:
        domain, = node["domains"]
        assert domain["projection"] == mode
        for step in domain["steps"]:
            selector = f'.trace[data-step="{step["step_id"]}"][data-status="{step["status"]}"]'
            expect(page.locator(selector)).to_be_visible()
    if mode == "e2e":
        check_flow_parameters(page)
        page.set_viewport_size({"width": 1050, "height": 760})
        page.locator("#fit").click()
        for card in page.locator(".node").all():
            expect(card).to_be_in_viewport(ratio=0.99)


def check_flow_parameters(page):
    page.locator(f"{CREATE} .node-title").click()
    inspector = page.locator("#inspector")
    for text in ("code", "run.unique", "parameter.code"):
        expect(inspector.get_by_text(text, exact=True)).to_be_visible()
    expect(inspector).not_to_contain_text("@flow-input")


def test_contract_blocker_follows_the_source_to_its_group(page):
    run(page, "stale-title", projection="contract")
    page.locator("#run-log").click()
    page.locator('.trace[data-step="read/fetch"][data-status=BLOCKED]').click()
    blocker = page.locator("#inspector .blocker")
    expect(blocker).to_have_attribute("data-blocker", "create/submit")
    blocker.click()
    expect(page.locator(f'{CREATE} .step[data-step="contract"]')).to_have_attribute("aria-pressed", "true")
    expect(page.locator("#inspector .check-toggle").filter(has_text="diff")).to_be_visible()


def test_local_numeric_mismatches_preserve_both_sides_on_run_and_replay(browser, tmp_path, monkeypatch):
    # Exercise the worker, transport, browser and stored snapshot with pairs
    # that would compare equal after an ordinary JavaScript JSON round trip.
    (tmp_path / "numbers.yaml").write_text("""
schema_version: 1
scenario: records.numbers
description: Check numeric fields without rounding or converting their types.
users: [reader]
steps:
  - id: read
    do:
      request: {method: GET, path: [records]}
    expect:
      response:
        - {check: field_equals, field: ratio, value: 1.0}
        - {check: field_equals, field: count, value: 1}
        - {check: field_equals, field: sequence, value: 9007199254740993}
        - {check: field_equals, field: revision, value: 9007199254740992}
""")
    (tmp_path / "numbers_host.py").write_text("""
from examples.minimal.adapters import build_adapters
from examples.minimal.app import AppResponse
from refracto.exporting import ExecutionHost, ExportFields

class Records:
    def handle(self, method, path, body):
        return AppResponse(200, dict(ratio=1, count=1.0, sequence=9007199254740992, revision=9007199254740993))

def factory():
    names = ("ratio", "count", "sequence", "revision")
    fields = ExportFields(responses=frozenset(("read", name) for name in names))
    return ExecutionHost(build_adapters(Records()), fields=fields)
""")
    monkeypatch.setenv("PYTHONPATH", str(tmp_path.resolve()))
    with workspace(browser, tmp_path, tmp_path / "runs", adapter="numbers_host:factory",
                   projections=("backend",)) as tab:
        doc = run(tab, "operator", full=True)
        assert doc["report"]["status"] == "FAILED"

        def pairs():
            issues = open_issues(tab)
            expect(issues).to_have_count(4)
            return [(row.locator("code").first.inner_text().split(" = ")[-1],
                     row.locator("code").last.inner_text()) for row in issues.all()]

        expected = [("1.0", "1"), ("1", "1.0"),
                    ("9007199254740993", "9007199254740992"),
                    ("9007199254740992", "9007199254740993")]
        assert pairs() == expected
        tab.locator("#history").click()
        tab.locator(".record[data-status=FAILED]").click()
        tab.locator("#reveal").click()
        expect(tab.locator("#back")).to_be_visible()
        assert pairs() == expected


def test_polling_preserves_repeated_header_checks_and_unselected_scope(browser, tmp_path, monkeypatch):
    (tmp_path / "status.yaml").write_text("""
schema_version: 1
scenario: records.pending
users: []
steps:
  - id: status
    do:
      request:
        method: GET
        path: [records]
        headers: {X-Group: example-opaque-header}
    poll: {on_timeout: FAIL}
    expect:
      response: [{check: success}]
""")
    (tmp_path / "pending.py").write_text("""
from tests.test_business_headers import ObservedApi
from tests.test_execution_evidence_repairs import adapters

class Pending(ObservedApi):
    def send(self, spec, session):
        result = super().send(spec, session)
        result.json = {"success": len(self.sent) >= 2}
        return result

def factory():
    return adapters(api=Pending([("X-Group", "example-opaque-header")]))
""")
    monkeypatch.setenv("PYTHONPATH", str(tmp_path.resolve()))
    with workspace(browser, tmp_path, tmp_path / "runs", adapter="pending:factory",
                   projections=("backend",)) as tab:
        result = run(tab, "operator")
        assert result["report"]["status"] == "PASSED"
        status, = result["report"]["domains"][0]["steps"]
        assert [x["attempt_index"] for x in status["checks"]] == [0, 1, 1]
        tab.locator(".step").click()
        headers = tab.locator(".check").filter(has_text="headers")
        expect(headers).to_contain_text("2 results")
        expect(headers.locator("h4")).to_have_count(2)
        for i in (0, 1):
            expect(headers.locator("h4").nth(i)).to_contain_text(f"Attempt [{i}]")
        expect(tab.locator("body")).not_to_contain_text("example-opaque-header")
        tab.locator("#modes [data-projection=e2e]").click()
        expect(tab.locator("#context")).to_contain_text("Not selected for this run")
        expect(tab.locator("#result")).to_have_count(0)
        expect(tab.locator(".node .badge")).to_have_count(0)
        expect(tab.locator("#run")).to_be_disabled()



def test_contract_pass_cannot_mask_incomplete_node_evidence(browser, tmp_path, monkeypatch):
    flow = "document_lifecycle.flow.yaml"
    for path in (ROOT / "examples/flow").glob("*.yaml"):
        shutil.copy(path, tmp_path)
    leaf = tmp_path / "read_document.yaml"
    source = yaml.safe_load(leaf.read_text())
    source["steps"][0]["expect"]["backend_state"] = [{
        "check": "object_field_equals", "object": "document", "id": {"from_flow": "document_id"},
        "field": "title", "value": {"from_flow": "title"},
    }]
    leaf.write_text(yaml.safe_dump(source))
    sidecar = "document_lifecycle.flow.scenarios.json"
    manifest = json.loads((ROOT / "examples/flow" / sidecar).read_text())
    manifest["scenarios"]["documents.flow_read"]["sha256"] = hashlib.sha256(leaf.read_bytes()).hexdigest()
    (tmp_path / sidecar).write_text(json.dumps(manifest))
    (tmp_path / "document_host.py").write_text("""
from studio.sample_hosts import _documents

def factory():
    return _documents("documents")
""")
    monkeypatch.setenv("PYTHONPATH", str(tmp_path.resolve()))
    with workspace(browser, tmp_path, tmp_path / "runs", adapter="document_host:factory",
                   projections=("backend", "contract")) as tab:
        select(tab, flow)
        doc = run(tab, "operator", projection="contract")
        result = doc["report"]["scenarios"][-1]
        assert result["status"] == "DEGRADED"
        assert [d["status"] for d in result["domains"]] == ["DEGRADED", "PASSED"]
        read = tab.locator('.node[data-id="read"]')
        read.locator(".node-title").click()
        expect(tab.locator("#inspector")).to_contain_text("Scenario overall")
        expect(tab.locator("#inspector")).to_contain_text("DEGRADED")
        expect(tab.locator("#inspector")).to_contain_text("Contract")
        expect(read.locator(".node-title")).to_contain_text("DEGRADED")
