"""Operator-selected example workspace. Browsing never imports an adapter."""

from contextlib import contextmanager

from refracto.exporting import ExecutionHost, ExportFields


# Keep target choices outside the declaration and pair each one with a
# compatible public example. A newly discovered YAML file gets no such grant.
EXAMPLES = {
    "examples/flow/document_lifecycle.flow.yaml": ("documents", "stale-title"),
    "examples/browser_flow/browser.flow.yaml": ("browser",),
    "examples/minimal/scenarios/create_and_delete.yaml": ("minimal",),
    "examples/documents/scenarios/permission_sessions.yaml": ("documents", "stale-session"),
    "examples/ui_hover_menu/scenario.yaml": ("records",),
}
TARGETS = {
    "documents": ("Documents", ("backend", "contract")),
    "stale-title": ("Documents / wrong title", ("backend", "contract")),
    "minimal": ("In-memory records", ("backend", "contract")),
    "stale-session": ("Documents / stale permissions", ("backend", "contract")),
    "browser": ("Records / Chromium", ("e2e",)),
    "records": ("Archive menu / Chromium", ("e2e", "frontend")),
}


def _documents(target):
    from adapters.documents import build_adapters
    from examples.documents.app import DocumentRestApp

    class WrongTitle(DocumentRestApp):
        """An isolated fault control. Change one receipt before normalization."""

        def handle(self, method, path, body=None, headers=None):
            response = super().handle(method, path, body, headers)
            if method == "POST" and response.status == 201:
                response.body["resource"]["document"]["properties"]["title"] = "Previous title"
            return response

    if target == "stale-title":
        app = WrongTitle()
    else:
        app = DocumentRestApp(permission_policy="session" if target == "stale-session" else "live")
    return ExecutionHost(build_adapters(app), fields=ExportFields(
        responses=frozenset({("create/submit", "title")})))


@contextmanager
def sample_host(target, projection):
    """Create a fresh target for one action. Frontend uses an explicit fixture."""
    if target in {"documents", "stale-title", "stale-session"}:
        yield _documents(target)
    elif target == "minimal":
        from examples.minimal.adapters import build_adapters

        yield ExecutionHost(build_adapters(), fields=ExportFields(
            parameters=frozenset({"item_name"}),
            responses=frozenset({("create", "id"), ("create", "name")})))
    elif target == "browser":
        from examples.browser_flow.run import application, build_adapters, verify_target_sources

        verify_target_sources()
        try:
            with application("async") as app:
                yield build_adapters(app)
        finally:
            verify_target_sources()
    elif target == "records":
        from examples.ui_hover_menu.run import adapters, application, mock_plan, verify_target_sources

        verify_target_sources()
        try:
            with application("css") as app:
                yield ExecutionHost(adapters(app), mock_plan=mock_plan() if projection == "frontend" else None)
        finally:
            verify_target_sources()
    else:
        raise ValueError("unknown sample target")
