# Run a Scenario or Flow and inspect its evidence

These commands use the current YAML format. The JSON format is provisional.
A declaration export shows what was specified. An execution report adds
what core observed and the decisions it actually made. Neither grants
approval or permission to release.

## Try a synthetic example

From a trusted source checkout with the development environment active, run
the following commands in the repository root. The sample host lives in the
checkout, outside the installed core. The example creates and deletes a
record in memory. Use a fresh destination in a trusted directory for each export.

```bash
refracto validate examples/minimal/scenarios/create_and_delete.yaml --export plan.json
PYTHONPATH="$PWD" refracto run examples/minimal/scenarios/create_and_delete.yaml \
  --adapter examples.minimal.adapters:build_adapters \
  --projection backend --projection contract
```

The first command calls no host. It writes a new file in the chosen directory.
Keep the file out of source control. The second runs the backend once and
replays its evidence for contract. It prints the aggregate status and the
name of a new file under `.refracto-reports/`. Supply `--output FILE` for
another new destination. For an ordered Flow use `validate-flow` and
`run-flow` with the same flags. A fixed `--run-time` uses the existing UTC
format, for example `2026-01-01T00:00:00.000Z`. It fixes neither unique IDs
nor the product clock.

Every execution requires explicit projections. Choose each of `backend`,
`frontend`, `e2e` and `contract` at most once. Contract needs backend in
the same invocation. Backend and live e2e can both write to real systems.
Use an isolated target and choose only the work you intend to perform.

## Trust and delivery

The operator chooses an importable Python module and zero-argument factory
on the command line. Only use trusted modules and a controlled Python import
path. An integration runs in the same process, can have side effects, and
controls its own logs. Neither YAML nor a convention in its directory can
select a factory. Validation, expansion and impact analysis never import a
selected host. Avoid untrusted directories in the Python search path.

Execution exits 0 only for PASSED. Exit 1 means a report was written with
a different outcome. Exit 2 indicates invalid input, invocation failure
or an export problem. A failed export can follow real operations. Inspect
the target before retrying. Core does not retry the execution to save a file.
Use a trusted, existing directory for explicit output paths. It
uses owner-only files, directory-relative operations, no symlink traversal
and create-only publication by hard link. Unsupported filesystems may
refuse export. The default directory is ignored by this checkout. Add the
same ignore rule in any other repository where you run these commands.

## What the two profiles contain

Both have `export_version: 1`, independent of YAML schema version, a kind,
a profile and the symbolic declaration captured before execution. Request
paths are logical segments, references stay symbolic, and repeated checks
keep their original positions. A Flow retains its ordered Scenario nodes.
File identities use digests. The document omits source directory names,
request headers, uploaded bytes, descriptive prose and literal input data.
A response header expectation with the same name as a declared request
header retains the check but withholds the name and value. This export is
narrower than the explicit source review provided by `--expand`.

An executed document also carries `report`, with the core outcome, domains,
steps, users, blockers, checks, attempt indices, associated declaration
positions and restricted explanations for omissions and errors. Unrecognized
free text is withheld. A grouped contract difference does not identify
the individual checks that failed. Missing observations have no invented
verdict. The default profile excludes runtime bindings and actual values.
**Share only with people authorized for the declaration and its dependencies.**
Audiences can still see authored paths, logical names and expected literals.

## Opt in to selected local data

The factory may return an existing `Adapters` bundle directly, or wrap it in
`ExecutionHost` to provide a mock plan or classify fields. For example, the
following host is suitable for the synthetic declaration above.

```python
from examples.minimal.adapters import build_adapters
from refracto.exporting import ExecutionHost, ExportFields

def build():
    return ExecutionHost(
        build_adapters(),
        fields=ExportFields(
            parameters=frozenset({"item_name"}),
            responses=frozenset({("create", "id"), ("create", "name")}),
        ),
    )
```

A classification alone releases nothing. Add `--full-local` explicitly to
each execution that needs local data. Every such file bears a warning and
must stay on the operator's machine. Classification is exact and excludes
wildcards. Use expanded, qualified IDs for Flow and included steps.

- `parameters` selects scalar inputs by top-level Scenario name. Referenced
  inputs must also be classified. Internal names beginning with `@`, child
  parameter slots, Flow inputs and stored histories stay out. Their compiled
  positions can change when fields move in the source.
- `responses` selects a pair of source step ID and normalized field.
  In the example this permits the ID actually bound by the delete step.
  The name can appear as a scalar difference if a field equality check
  fails. A missing field is distinct from a present null. Whole lists and
  objects and their selected children do not inherit disclosure.
- `objects` selects triples of step ID, logical object type and field name.
  Only fields both declared and requested in a recorded observation qualify.
  Ambiguous or incomplete observations cannot yield a selected object's value.

Runtime sources used in declared request headers and their tracked aliases
are withheld even when listed. Neither profile exports sessions, raw
recordings, exception text or trace IDs. Trust the host to keep credentials
out of declarations and classified business data. The exporter cannot
recognize an arbitrary secret string copied into another business field.
Recheck classifications when changing the source or the mapping.

## Python entry points

`refracto.exporting.declaration_document(path)` reads an unbound Scenario.
`run_document(path, host, projections=("backend",))` returns a JSON-ready
document after one execution. Use `flow=True` with either function for an
ordered Flow. Only `full_local=True` on that specific run permits disclosure
under the host policy. Both entry points accept source paths to avoid
attaching an old file identity to a caller-modified plan. Python callers
own the secure storage of their returned data.
