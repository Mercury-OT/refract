# Refract Studio

Studio displays real declarations and core decisions in a local browser.
It operates on one checkout, reads YAML without writing it, and saves a
snapshot of each completed run to a private directory. An ordered Flow
runs as one unit. The project browser also supports standalone Scenarios.

## Start with isolated examples

Use a trusted checkout on macOS or Linux, Python 3.11 or newer, and a current
Chromium browser. Run in the repository root with the project environment
active. Studio lives outside the installed core package.

```bash
uv sync --locked --extra dev --extra browser
.venv/bin/python -m playwright install chromium
.venv/bin/python -m studio --examples
```

Open the loopback address printed in the terminal. Keep the process running.
Stop it with Ctrl+C. The address may change on restart. Use `--port` to
select a port. The browser examples need Playwright and Chromium. The
in-memory Backend and Contract examples work with the core environment
alone. The web client uses `JSON.parse` source context and `JSON.rawJSON` to show both the
type and exact digits of comparisons.

| Example | Selection | What to look for |
| --- | --- | --- |
| `documents.lifecycle` | Backend, Documents | Create, update and read in order. Select a node for its parameters and writes. |
| Same Flow | Backend, Documents / wrong title | A fresh target returns the wrong title on creation. Inspect the failed check and follow a blocked read back to its cause. |
| Same Flow | Contract, Documents / wrong title | Backend runs once. Contract compares those recordings. Switch to Backend to see the individual field check. |
| `records.browser_lifecycle` | E2E | A real browser creates, edits and reads a record against an isolated local app. |
| `minimal.create_and_delete` | Backend or Contract | Run one Scenario with an ID reference. |
| `documents.permission_sessions` | Backend or Contract | Compare the normal target with the one that retains revoked access. |
| `records.browse_archived_via_menu` | Frontend or E2E | Exercise a menu with a mock response or a live local app. |

Choose a projection, press **Run Flow** or **Run Scenario**, review the
target and confirm. Navigation and projection changes never start a run.
Contract requires Backend, which can write to the target. A dot on the
projection switch marks recorded results. An unavailable target disables Run.
Service errors have no core verdict. A timeout or failed save can follow real
side effects. Check the target and history before retrying.

Click a step or log row to see its operation and checks. Expand checks
individually or together. Indexes in brackets are zero-based. A contract
group result supplies no individual verdict. A source declaration can have
no observation. Only core provides pass or failure decisions. History opens
the original snapshot on the same canvas. **Exit replay** restores the prior
selection. Use **0** to fit the plan, **F** for focus, and the panel edges
to resize. Drag blank space to pan.

## Open a trusted declaration directory

```bash
.venv/bin/python -m studio --project examples/minimal/scenarios
```

This mode has no execution target. Select a directory of reviewed YAML files.
Discovery skips hidden entries, symlinks, `venv` and `node_modules`. A Flow
needs its pinned manifest and dependencies. A Scenario that requires a Flow
may appear as unavailable on its own. Click **Reload project** after changing
files. If the source identity changes before execution, review it again.

To enable execution, explicitly register an importable zero-argument factory
and its supported projections on the command line. For example, the following
command authorizes the bundled in-memory target for this project.

```bash
.venv/bin/python -m studio --project examples/minimal/scenarios \
  --adapter examples.minimal.adapters:build_adapters \
  --projection backend --projection contract
```

The operator is responsible for the factory, its compatibility with **every**
valid entry in that directory, the Python import path and the target. Use
isolated targets. The factory returns `Adapters` or `ExecutionHost` as
described in the [export guide](../docs/report-export.md). Only the operator
can enable target code. Neither the project files nor the browser select a
module. One run per service is allowed at a time. It uses a separate worker
with a 120-second default timeout, adjustable with `--timeout`. A worker is
a lifetime boundary. It can run arbitrary trusted code. Only the final report is published.

## History and disclosure

Use a trusted local account and browser. Keep the service on loopback.
Reports are version 1 core exports in Studio history envelopes. The default
store is `~/.refracto-studio/<workspace>`, scoped to the project root and
mode. Custom runs use the label `operator`. Use a separate `--store` for each
adapter or environment in a shared project. Choose a private directory
outside source control with mode 0700, an existing parent and no symbolic
links. Keep files private and remove them there when no longer needed.
Studio skips incompatible and structurally damaged entries. The store does
not authenticate the contents against a malicious local writer.

Default snapshots retain symbolic declarations and outcomes. Share them only
with readers authorized for the source and its dependencies. To inspect an
approved scalar difference, enable **Include approved local data** on the
wrong-title example. Its host permits that response field explicitly. The
expected reference stays symbolic. A full-local report requires confirmation
again on each historical open and carries a persistent warning. Never share it.
The interface cannot recover omitted fields, raw exceptions, credentials or
values absent from the [export](../docs/report-export.md). The current
standalone catalog can show Grid. Saved snapshots omit that metadata.

This integration does not edit declarations, provide branch scheduling,
stream live step results or install a background service.
