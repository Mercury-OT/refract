# D3. Explicit execution and provisional JSON evidence

**Scope authorized on 2026-12-11.** Follow D1 and D2. Verify the implementation
independently before local acceptance. Submission is a separate decision.

## Responsibility and limits

Provide a common Python export path and explicit CLI dispatch for Scenario
and ordered Flow. The CLI used to depend only on declaration code. The
maintainer now authorizes it to load a **runner-selected** host factory on
execution commands only. Core still imports no product code by default.
Existing validation, expansion and impact commands retain their behavior
and never call a host. Public inputs are existing core contracts and
synthetic examples. No change to YAML, projection decisions, pass semantics,
adapters' view of actions, Flow policy or one-level inclusion.

The exchange format and the D2 associations are provisional. Use a dedicated
export version independent of schema_version. Readers must not infer a
verdict from counts, absence of checks, publication of a file or a digest.

## Commands

- `refracto validate PATH --export FILE` and `validate-flow` export unexecuted
  declarations only. Exclusive with `--expand`. No bound parameters, host,
  clock read, generated run value, execution status or simulated success.
- `refracto run PATH --adapter package.module:factory --projection backend`
  and `run-flow` require an explicit importable host factory and one or
  more explicit, nonduplicated projection names. No automatic execution.
  Contract requires explicitly selected backend. Invalid selections fail
  before import. No filename, code expression or module choice from YAML.
  Never add the declaration directory to the module search path.
- Instantiate a trusted zero-argument factory once. It supplies the existing
  Adapters bundle or a host configuration with that bundle, optional mock
  plan and optional disclosure policy. The factory receives no expectations.
  Importing and running it executes trusted local Python. No sandbox,
  plugin discovery, product integration or new credential store.
- Accept optional `--run-time` for the existing fixed UTC clock. Use existing
  defaults for file and timing limits. Preserve projection-specific run
  values and backend replay ownership. Exit 0 for successful validation
  or strict PASSED, 1 for a completed non-PASSED report and 2 for usage,
  validation, invocation or export failure. Never return 0 after a failed
  export. Print safe status and destination only. Do not forward arbitrary
  exception text, offending argument values, host paths from the input,
  diagnostic detail or anything from the data payload to the terminal.
  Host output remains the host's responsibility.
- Write a new JSON file. Default to a unique name inside the git-ignored
  `.refracto-reports/` directory. Allow `--output FILE` for a chosen
  destination. Require `--full-local` on each execution for local data,
  never via environment, YAML, a host option or a saved preference.
  Always label the local document as containing real data and unsuitable
  for sharing. Use owner-only file permissions where supported, reject
  existing paths and symlinks, avoid partial output, and do not overwrite
  unrelated files. Detect invalid destinations before executing actions
  where possible. Do not re-execute a run for any export failure.

## Declaration snapshot

Load once through the existing loader. Take the unbound projection input
and its source identity from those same bytes before invoking an integration.
The runner binds separate copies. Do not reconstruct the original by
substituting report values or reading the path again. Execution and
standalone export must produce the same declaration for the same sources.
Retain root digest even with an all-include parent. Preserve included
identities, digests, resolved user mappings, source locations, ordered nodes,
Flow pins and symbolic references. Exclude local filesystem paths.

Use a closed schema with an explicit field selection for every record.
Never recursively serialize report objects, copy arbitrary dictionaries of
metadata, or publish the full expansion view. Honor sensitive field metadata
by default. A separate approved projection of declaration structure can
read specific parts of otherwise sensitive containers without releasing
bound data. Unknown fields stay out.

- Include logical users, named parameter slots and symbolic references,
  ordered actions, request methods and logical path segments, locations
  and names of declared checks, the fields checked and their expected
  literals or symbolic references. Distinguish authored literal dictionaries
  from references. Preserve zero, false, empty string and null.
- Omit parameter values, literal form/fill data, body and query values,
  arbitrary descriptive prose, filenames and local paths. Preserve the
  presence of omitted operations or input shapes and references as safe.
  Keep all request header names and values out, including declarations,
  plans, recordings and derived values. No upload content or session
  material. Declarations must already keep credentials out of exposed
  business expectations, identifiers and paths. A source literal cannot
  be made public merely by exporting it.

## Runtime, both profiles

Use the same document version and hierarchy for runs and Flows. Preserve
selection, core status, logical user, steps, checked and unchecked scope,
blocker links, D2 locations, grouped diffs, attempts and observed results
without flattening multiple nodes. Use a closed set of safe causes.
Unrecognized free text, adapter skips, diagnostic notes and arbitrary
error or check details must not be copied. A generic withheld reason is
preferable to a speculative explanation. Never map missing evidence to
a successful check. Do not treat the default profile as public. Its
audience must be authorized for the approved source and dependencies.

## Local profile

The maintainer requires a positive classification by the runner. **Only
explicitly named business fields** can be released. Missing, duplicate,
ambiguous or malformed classifications cannot widen the set. Restrict the
release keys to exact sources, no wildcard or implicit name inheritance.
A host may classify data without enabling this profile. An empty policy
hides all unclassified data even under the explicit flag.

- Allow scoped scalar binding values from their approved response source,
  classified parameter values, observed scalar field equality differences
  and named fields of existing object observations. Capture a missing or
  null discrepancy distinctly at comparison time, never by parsing
  free text or rerunning a check. Keep object/list comparisons value-free.
  No unclassified nested properties, historical store dumps or raw bodies.
- Use fully qualified step identity across includes and Flow. Keep
  dictionary selection and member selection distinct from their parent.
  No alias may authorize a different or unclassified source. Prevent
  request-header inputs from surfacing through bindings, run parameters,
  concatenation or Flow copies. If source tracking is insufficient, omit
  the value. Never export authentication/session objects, HTTP request
  headers, exception text, raw recordings, upload bytes, or trace IDs.
  The trusted runner is responsible for vetting business fields and
  keeping credentials out of approved data. This mechanism does not
  recognize secrets inside arbitrary strings or contain hostile host code.

## Acceptance

Test a real subprocess with a synthetic installed host, both invocation
shapes, strict and nonpassing exits, invalid arguments, declaration-only
isolation, explicit projection selection, contract replay, mock configuration,
one-level includes, repeated Flow nodes, exact source identities and a source
change during execution. Confirm no extra calls. Challenge both profiles
with independent synthetic markers in every excluded channel, headers reused
as other inputs, misclassification, repeated and partially classified values,
zero, false, null, empty and absent, complex comparisons, changed files and
unavailable evidence. Test permissions, symlinks, conflicts and failed
writes. Prove strict JSON with a version, no passthrough serialization and
no unintended new adapter dependency. Require independent review, the full
suite including Chromium, both core-only runs, litmus, lock, hygiene, diff
and the five unchanged complexity ceilings. Record actual limitations.

## Implementation boundaries for this revision

- `refracto.exporting.declaration_document(path, *, flow=False)` takes a source
  file. `run_document(path, host, *, projections, flow=False, run_time=None, full_local=False)`
  takes a source file and returns a JSON-ready document for that one execution. Its top-level fields
  are `export_version` (1), `kind` (scenario or flow), `profile` (default
  or full-local), `declaration`, and only after execution `report`. Local
  output adds `warning`. The sole aggregate decision is `report.status`
  from core. Do not synthesize a report on invocation failure.
- `ExecutionHost(adapters, *, mock_plan=None, fields=ExportFields())`
  is the optional factory result. The shorter Adapters-only form has no
  classified fields. The host owns classifications independently of CLI
  opt-in. It never sees the checks or an expanded declaration.
- Use immutable exact sets of parameter names, (qualified source step,
  normalized field) response pairs, and (qualified step, logical object,
  field) observation triples. For this revision release only verified
  JSON scalars. Nested dictionary/list values remain withheld, including
  selected children of a classified container. No field in a container
  inherits release from its parent. Preserve legitimate scalar bindings
  and discrepancies even for false, zero and empty string. Projection
  identity scopes actual values, including generated parameters. Withhold
  ambiguous aliases, compiled input slots, names beginning with `@`,
  and Flow history. Only stable top-level Scenario parameter names qualify.
  Include and Flow response and observation grants use qualified steps. No new Scenario classification syntax.
- Selection of a known non-sensitive presentation field does not override
  a later sensitive marker. The small explicit exceptions for symbolic
  source inspection and classified local scalar disclosure are tested
  separately. Retain only a structured, sensitive, non-comparing scalar
  difference on a failed scalar `field_equals` comparison supported by
  the existing renderer. This is metadata, never a new status or check.


## Clarifications following independent challenge

A source digest cannot establish that a caller left a mutable loaded plan
unchanged. The public Python entry points therefore take file paths. Only
private execution helpers receive the fresh loader result. Execution and
declaration review never share a caller-supplied mutable plan.

An input index is not a business field identity. Include and Flow positions
can move after harmless source reordering and re-pinning. Their generated
names are never grants, even when a generated name gains extra leading
characters to avoid a collision. Preserve the original parameter names
alongside the symbolic slots to distinguish those references.

Use an operator-controlled output directory. Compare the still-open
temporary file with its directory entry and check the published file
identity. Reject unexpected substitution and never clean up an entry
found to belong to someone else. No protection against hostile concurrent
directory manipulation or a malicious in-process host is claimed.

## Local acceptance, 2026-12-12

Independent review passed 358 targeted cases and checked JSON round trips
for 72 standalone declarations. The separate disclosure review passed 124
tests and 34 additional probes covering publication, field protection,
parameter reordering and projection boundaries. Both reviewers verified
their earlier findings were closed. An integration must still classify
business fields correctly and control the host and destination directory.

- `python -m pytest tests/test_exporting.py tests/test_cli_execution.py tests/test_export_plan.py tests/test_disclosure.py tests/test_opensource_litmus.py -q -o addopts='' --tb=short`
  passed 124 tests.
- `python scripts/run_tests.py --output-dir "$OUT" --suite-timeout 600 -- -o addopts='' -q --tb=short`
  passed 6,214 tests on each isolated Python 3.11 and 3.12 environment.
  Each core run skipped one optional dependency check.
- `python scripts/run_tests.py --output-dir "$OUT" -- -o addopts='' -q -r fEs --tb=short`
  passed all 7,679 tests including Chromium and the demo. The run had
  one dependency deprecation warning and completed process cleanup.
- The documented synthetic example produced identical declarations offline
  and in both execution profiles. Backend and contract passed. The selected
  parameter and bound ID appeared only with local opt-in and classification.
  The local file carried the warning and owner-only mode 0600.
- Lock, hygiene and diff checks passed. Commands exited 0. Radon 6.0.1 on
  Python 3.12.13 measured 144, 114, 110, 43 and 53 in D1 table order.
  No function exceeded its baseline. The review used public sources and
  synthetic inputs.

Architect acceptance covers the provisional exchange and CLI scope.
Submission requires separate authorization.
