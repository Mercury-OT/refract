# Selected compatibility notes

Recorded on 2026-10-31 from public commit history. This is a selected migration
record, not a complete project changelog or a newly published package release.
The development package version remains `0.1.0`; use the commit anchors below
when identifying these Python interface changes.

## Unreleased. Positive control for object absence

An empty lookup alone can no longer pass `object_absent`. Add an earlier
backend-state `object_field_equals` lookup that finds one object of the
same type in the same run, execution projection and probe source. Prefer
the same ID for deletion. No syntax or port changes are required. See the
[revised contract](SCENARIO.md#business-object-state-observations).

## 2026-12-11. Execution error diagnostics

Integration failures now identify an operation and a fixed category. Code
that parsed exception messages from step details should use step status
and the reported operation instead. A failing recorder factory or adapter
lookup outside a step raises a sanitized `ValueError` before a report can
be returned. Inspect the failing integration locally for deeper diagnosis.
Normal returned data and recordings can still contain private values.

## 2026-11-21: opt-in live background WebSockets

`BackgroundWebSocket(path, query_keys=())` and the optional
`BrowserNetworkPolicy.background_websockets` configure an exact same-origin
background connection for a live Chromium page. Existing positional policy
arguments and Scenario YAML are unchanged. Mock mode never connects or reports
a simulated open. See [usage and limits](docs/browser-support.md#background-websockets).

## 2026-11-17: bounded background HTTP compatibility

The [background HTTP repair](docs/tasks/browser-background-http-compatibility.md)
adds `ResourceRoute(origin, path_prefix)` and optional
`BrowserNetworkPolicy.resource_routes` for explicit Fetch/XHR GET/HEAD assets.
Existing positional policy arguments remain valid. Routes do not authorize new
origins or credentials and cannot overlap API mappings.

Live unassociated JSON-array API requests keep their original wire bytes. They
produce the fixed note `background request body not represented`, not an invalid
typed recording. Associated and mock arrays remain unsupported. Consumers of
`diagnostic_notes`/`not_checked` should recognize this third safe note; YAML,
RequestSpec body types, report statuses and assertion semantics are unchanged.

## 2026-11-15: browser single-file selection and submission

The [browser upload task](docs/tasks/browser-single-file-upload.md) adds
`do: select_file` with `file: {path, sha256}` and permits the existing single-file
descriptor under a click's `expect.request.files`. Format 1, one-level inclusion
and assertion vocabulary remain. API file-free adapters retain their behavior.

UI drivers explicitly opt into `supports_file_selection(mode)` and
`supports_file_requests(mode)`, both default false. `UiActionPermit.file` is an
optional frozen UploadFile; selection returns `UiFileSelection(target_matches,
file)` in evidence's `file_selection`, retained on StepResult. File bytes remain
hidden from default representations. Action ports still receive no expectations.
The native browser helper uses frozen in-memory input and complete binary
request segments; unavailable segments error instead of using declared bytes.
BrowserSupport accepts host-side FileConfig; this is not a universal browser
memory cap. See the task for scope and failure classifications.

## 2026-11-10: fixed single-file API input

The [upload task](docs/tasks/single-file-upload.md) adds optional `do.request.files`
with exactly one `{path, sha256}` descriptor. Format 1 and one-level inclusion
remain. `RequestAction` and `RequestSpec` gain optional keyword-only `files`;
values are frozen `UploadFile` objects containing filename, raw bytes and digest,
not local file paths. Resolvers must preserve them and drivers must explicitly
opt in with `supports_file_upload()`, default false. File-free adapters need no
migration. Core remains free of HTTP or product dependencies.

RequestSpec's path/body, RecordedResponse's JSON/text and NormalizedResponse's
fields/raw are now hidden from their default representations, alongside upload
bytes and filenames. Readback responses can contain the uploaded content too.
The values remain available through explicit field access; callers must select
diagnostic fields rather than depending on the former default repr. Arbitrary
serialization is not a safe publication mechanism.

`FileConfig` supplies per-file and composition-wide budgets to the loader and
run entry points outside YAML. Files are checked and frozen before execution;
include/Flow use the declaring Scenario's source directory. Upload requests
accept only flat text body fields. This API slice introduced no browser
file-selection action, new assertion or content transformation. A client
recording does not independently prove server receipt or persistence. Browser
selection was separately authorized in the later entry above.

## 2026-11-09: bounded object-state waiting

The [object-wait task](docs/tasks/object-state-polling.md) adds optional
`object_poll: {on_timeout: FAIL}` on a request-bearing step. Format 1 and the
probe port are unchanged; existing declarations keep one-shot object reads.
Only read-only observations repeat, for one exact object identity, under the
caller's existing PollConfig. No GET-poll/span combination or YAML budget is
added. Query/evidence errors do not retry; deadline exhaustion fails.

Step gains an optional keyword-only `object_poll`; StepResult gains separate
value-free wait metadata. HTTP attempts remain HTTP attempts. Adapters must
bound individual reads and close resources; synchronous probes cannot be
forcibly interrupted by core. Raw observations remain sensitive report data.

## 2026-11-09: exact-ID object absence

The [bounded absence task](docs/tasks/object-absence.md) adds only
`expect.backend_state.object_absent` with `object` and referenced `id`.
Format 1, inclusion depth and Python port signatures remain unchanged. The
existing ObjectStateProbe receives an empty field tuple for absence-only queries;
it must still perform an actual complete lookup and return any matching object.
An empty field selection never means that the object can be omitted.
Complete zero matches pass; one object fails; incomplete, ambiguous or invalid
evidence errors. Equality retains its existing zero-match failure semantics.
Backend/live e2e evaluate storage evidence; frontend/contract do not query storage.

## 2026-11-08: strict passes and execution-evidence repairs

The [bounded repair](docs/tasks/execution-evidence-repairs.md) changes
DomainResult.passed, RunReport.passed and FlowReport.passed to exactly
`status == "PASSED"`. Existing status/continuation/Flow publication rules remain.
Python callers that deliberately accept DEGRADED must now inspect status
explicitly; no permissive compatibility alias is added. YAML and schema_version
1 are unchanged. This records a Python behavior change, not a package release.

Backend StateProbe facts now receive the same exact type and trace checks as
live UI, including polling observations. A contradictory API response trace is
also rejected. Valid request-side correlation without a server echo is preserved.
Missing probe remains degradation; invalid evidence is ERROR; genuine assertion
mismatch remains FAILED. Backend adapters must return the requested trace with
their actual StateFacts, not a lookalike object or unrelated facts.

BrowserSupport keeps post-hover/Escape mock isolation, but an actual blocked
mock API request now errors rather than letting the changed page be judged as
a product failure. Existing callers that tolerated these blocks must treat them
as unsupported execution. Ordinary unrelated connection failures retain each
transport's existing policy: diagnostic in native collection, acquisition error
in legacy routing. Whole-page uncaught exceptions remain errors; their category
does not claim association with the current action. Safe finite categories now
survive the browser/action boundary without exposing exception payloads.
UI context-close failures now use the same fixed-category boundary even without
declared business headers; callers must not depend on raw cleanup exception text.
If cleanup also fails, the original action error remains visible.

Background diagnostic work is reserved before reentrant collection. Pressure
controls inspect actual reads and foreground evidence, not just retained records.
This does not add general browser support, ignore required evidence, relax
credential policy, or guarantee performance on arbitrary hosts.

## 2026-11-03: explicit Escape input operation

The [bounded Escape task](docs/tasks/ui-escape-press.md) adds literal `key: Escape`
to the existing press shape, retaining schema_version 1 and one-level includes.
Escape accepts UI checks only. Existing Enter declarations and behavior remain.
The existing supports_key_press(mode, key) capability is checked for each requested
key before UI effects; an Enter-only driver does not automatically support Escape.
The existing UiKeyPress receipt now accepts the exact declared Enter or Escape;
Python port signatures and assertion vocabulary do not change.

BrowserSupport requires the same unique already-focused input through collection.
Escape receives a real down/up pair without Enter's keypress/form chain. Its
requests stay diagnostic; after Escape, unassociated mock API traffic is blocked
for the remaining context lifetime, like the post-hover policy. No focus repair,
general dialog-dismissal guarantee or new HTTP association is introduced.
An unsupported paused secondary target now closes its owned context so an
in-flight key dispatch cannot remain waiting after only the new tab was closed.
The target is never resumed; normal failure cleanup retains resource ownership.

## 2026-11-03: explicit UI hover

The [bounded hover task](docs/tasks/ui-hover.md) adds `do: hover` with literal
target and existing UI checks. It retains schema_version: 1, one-level includes
and the current Scenario/Flow structure. This first slice rejects request,
response and backend_state sections on hover; a later click remains a separate
step with its own request evidence.

Custom drivers explicitly opt in through supports_hover(mode), default false.
Completed hover evidence requires a frozen keyword-only UiHover in
UiActionEvidence.hover, with strict integer target_matches equal to 1 and
pointer_on_target exactly true. Other actions omit it. Core retains an owned
StepResult.hover copy; both fields are hidden from default repr. Existing permit
arguments and operation-only ports are unchanged. Skipping the action or
claiming associated HTTP traffic cannot substitute for pointer evidence.

Unsupported drivers fail before authentication/context creation. BrowserSupport
requires a unique visible unobscured in-viewport main-document target; it does
not scroll, click, focus, or move away and back to manufacture a hover result.
See the [browser guide](docs/browser-support.md) for evidence limits. Backend and
contract cannot verify hover; requestless backend steps remain NOT_APPLICABLE,
and a hover-only backend/contract run remains EMPTY.

## 2026-11-01: Enter-triggered same-page form handlers

The [bounded form task](docs/tasks/enter-form-submission.md) extends BrowserSupport
without changing YAML, Python ports, core or the key receipt. A pinned native
default submitter may carry the actual Enter operation into its owning form's
submit handler. The product must itself cancel navigation; its finite fetch/XHR
then uses the existing request association and checks. Programmatic submission
methods establish a null invocation scope rather than borrowing a keyboard
callback's evidence. No focus repair, native document submission or extra action
is added. Existing Scenario and adapter bytes are reused by the new
[form consumer](examples/ui_enter_form/README.md).

## 2026-11-01: explicit Enter input operation

The [bounded Enter task](docs/tasks/ui-enter-press.md) adds `do: press`, target
and literal `key: Enter` without changing schema_version: 1 or include depth.
Existing YAML is unchanged. Step.key is optional and keyword-only;
UiActionPermit.key is optional and covered by permit integrity checks.

Custom UI drivers explicitly opt in through supports_key_press(mode, key), whose
default is false. Completed press evidence requires UiKeyPress in key_press;
core checks strict counts/focus/key and retains an owned report copy. Ordinary
actions omit it. perform_step signatures do not change and receive no assertions.
BrowserSupport owns unique focused-input delivery and capture; it never focuses
the input on behalf of a press. See the
[browser contract](docs/browser-support.md#enter-on-an-already-focused-input).

## 2026-10-31: bounded same-tab object navigation

BrowserSupport can retain an actual scoped-click selection across a supported
same-origin HTML document replacement. Existing ObjectTarget mappings and the
perform_step signature are unchanged. No Scenario migration or schema-version
change is required. A native anchor must itself be the mapped control; a trusted
click handler may also navigate synchronously. Deferred navigation, redirects and
forms are not added. New-document startup requests remain background, and the
destination still needs its declared UI checks. See the
[browser guide](docs/browser-support.md#object-specific-clicks) and
[task contract](docs/tasks/same-tab-object-navigation.md).

## 2026-10-31: object-specific UI click selection

See the [scoped task](docs/tasks/ui-object-target-selection.md) for authorization
and delivery gates. This addition keeps schema_version: 1 and the existing
perform_step signature; ordinary clicks retain their previous mapping.

- A click may now carry object_id. Step and UiActionPermit hide it from default
  repr; it participates in permit signing and strict integrity checks.
- StepwiseUiDriver.supports_object_targeting(mode) defaults to false. Drivers
  supporting scoped clicks must opt in explicitly. Unsupported Scenarios fail
  before UI context creation instead of silently ignoring the ID.
- Scoped UiActionEvidence must contain UiObjectSelection with the actual ID and
  exact integer object_matches/control_matches, both 1. Core checks and copies
  this into StepResult.object_selection. Unscoped evidence must omit it.
- BrowserSupport.perform accepts ObjectTarget as an alternative to url/selector.
  Map existing product identity using rows, relative control and read_id; do not
  inject identity metadata or guess from labels/order. The helper supplies the
  selection receipt and protects selection at click dispatch.

See [the mapping guide](docs/browser-support.md#object-specific-clicks) and
[synthetic consumers](examples/ui_object_targets/README.md). A custom adapter's
receipt is a checked claim, not independent proof of its truthfulness.

## 2026-10-27: operation-only adapter inputs

Commit: `ee4691e0daf04826050b4ea06e94159cee787557` (inspect with `git show <commit>`).

Request resolvers and UI operations no longer receive Scenario, Step or
expectation objects. This reduces accidental dependence on assertions and
mutation of shared declaration data; it does not sandbox adapter code.

| Interface | Before this commit | Current form |
| --- | --- | --- |
| Request resolver | `resolve_request(scenario, step, request)` | `resolve_request(action: RequestAction) -> RequestSpec` |
| UI context creation | `open_stepwise(scenario, session, *, mode, mock_plan=None, mock_queue=None, user=None, session_generation=0, context_id="")` | `open_stepwise(session, *, mode, mock_plan=None, mock_queue=None, user=None, session_generation=0, context_id="")` |
| UI primitive | `perform_step(scenario, step, context, permit)` | `perform_step(context, permit, *, business_header_names=())` |
| UI permit | Included `resolved_bindings` | That field is removed; core retains the binding map. |

For bound methods, the usual `self` parameter is unchanged and omitted above.
To migrate an adapter:

1. Read the resolver's prepared `method`, `path`, `body`, `query` and `headers`
   from `RequestAction`. Preserve the declared business values. Its outer object
   is frozen and its nested data belongs to that invocation.
2. Open UI contexts using the session and explicit lifecycle arguments. Perform
   the primitive described by `permit.action`, `permit.target` and `permit.value`;
   do not recover Scenario or Step access through another route.
3. Accept the immutable, sorted, lowercase `business_header_names` tuple for
   credential-header collision checks. These are names only, not expected
   header values or instructions to inject headers into browser traffic.
4. Remove reads of `permit.resolved_bindings`. Session/context identities and the
   explicit mock queue retain their existing ownership and lifecycle rules.

There is no legacy-signature retry. An incompatible operation remains a visible
execution error rather than receiving the old declaration arguments. Context
close and snapshot signatures are unchanged. This commit did not change Scenario
YAML, include pins or execution states.

See the [current onboarding contract](docs/onboarding.md#the-minimum-integration-surface),
[browser adapter example](docs/browser-support.md),
[approved specification](docs/tasks/action-port-boundary.md) and
[signature/ownership regression tests](tests/test_action_port_boundary.py).

## 2026-10-26: scoped generated values and binding-helper return

Commit: `bb9c680ac68a4b3fb7fe5ce422807174edce569a` (inspect with `git show <commit>`).

This affects direct callers of
`refracto.declaration.run_values.bind_run_values`, a low-level declaration helper,
not an adapter protocol. Its arguments remain `bind_run_values(scenario, *,
run_time=None)`, but the return changed:

- Before: `(bound_scenario, token_or_none)`, with one generated token.
- Current: `(bound_scenario, unique_values)`, where `unique_values` is a copied,
  flat mapping from compiled source-parameter names to their generated strings;
  it is empty when no unique source was generated.

Keep the second result as a mapping; do not treat it as a string or arbitrarily
select its first value. Each independent source parameter generates its own
value; references to the same source reuse that value. Repeated includes have
separate default sources, while explicit parent references intentionally share.
Retain the original symbolic Scenario for a fresh execution: binding an already
bound Scenario is rejected. Direct projection callers must use the prepared
Scenario; contract must reuse the backend's frozen declaration and recordings.

Ordinary `run_scenario` callers do not call this helper themselves. The runner
prepares separate values for executable projections and lets contract reuse the
backend values, avoiding accidental collisions between independent writers.
This selected Python note does not replace the same commit's
[parameter literal and generation rules](SCENARIO.md#parameters-and-prior-response-values).

See the [scoping specification](docs/tasks/scoped-unique-values-literal-parameters.md)
and [binding regression tests](tests/test_scoped_unique_binding.py).
