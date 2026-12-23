"""Bundled UI samples exercise the real browser ports in Studio."""

from pathlib import Path

import pytest

from studio.execution import catalog, execute


@pytest.mark.parametrize("target,projection", [
    ("browser", "e2e"),
    ("records", "e2e"),
    ("records", "frontend"),
])
def test_browser_sample_host(target, projection):
    args = (Path.cwd(), True, None, ())
    entry = next(e for e in catalog(*args) if target in {h["id"] for h in e["targets"]})
    doc = execute(*args, dict(key=entry["key"], revision=entry["revision"], target=target,
                              projection=projection, full_local=False))
    assert doc["report"]["status"] == "PASSED"
    assert doc["declaration"] == entry["document"]["declaration"]
    nodes = doc["report"].get("scenarios", [doc["report"]])
    assert len(nodes) == (3 if target == "browser" else 1)
    for node in nodes:
        domain, = node["domains"]
        assert domain["projection"] == projection
        for step in domain["steps"]:
            assert step["declared_checks"] == entry["scopes"][projection][step["step_id"]]
