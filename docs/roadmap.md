# Public roadmap

This is the single public priority and status index for the tasks listed here.
It is a deliberately bounded plan, not an inventory of every possible feature.
Listing a task is not blanket permission to implement, submit, or release it.

## Document authority

| Document | Responsibility |
| --- | --- |
| [MANIFESTO.md](../MANIFESTO.md) | Principles and long-term vision, not a list of implemented guarantees. |
| [SCENARIO.md](../SCENARIO.md) | The currently implemented declaration and execution contract. |
| This roadmap | Public task priority, status, and links. |
| `docs/tasks/` | Each task's decisions, scope, open implementation decisions, and acceptance requirements. |

A proposed example in a task does not change the supported language. When an
implementation is accepted, its contract, examples, tests, and usage guides must
be updated together. Keep status in this index rather than independently
maintaining it in multiple summaries. Historical records remain historical;
they are not silently rewritten to describe later decisions.

## Maintainer decision: R1 revision, 2026-10-27

**R1: no transformations in declarations.** Value construction contains no
expressions, branches, loops, templates, function calls, conditions, or default
fallbacks. It contains no operation that changes an operand's content, including
formatting, timezone conversion, truncation, case conversion, or arithmetic.
The only permitted value-composition operation is bounded string `concat`;
each operand's content remains unchanged. **Allow composition; prohibit
transformation.**

This revises R1's former prohibition of concatenation; it does not create an
exception to that prohibition. `concat` is legitimate under the revised R1.
The supporting use case is a unique identifier whose shape is constrained by
the target, such as a generated identifier combined with a fixed email domain
or username fragment. The source and composition must be reviewable without
executing the Scenario; this does not mean generated or observed values are
known at load time. Unique values reduce identifier reuse; they do not guarantee
environment isolation or cleanup.

The original [bounded-composition task](tasks/run-values-concat.md) records
functional approval on 2026-10-22 and delivery in `50996af`. That task did not
explicitly surface its conflict with R1's former wording in the specification
gate. This was a process gap, corrected by this maintainer ruling on 2026-10-27;
the historical authorization and delivery records remain unchanged.

The committed composition scope is **parameter-level `concat`, with string
literals and references to string-valued parameters**. Other currently accepted
composition forms are outside that commitment. In particular, step-level
composition using prior-response operands (`from_step` with `response_field`)
and composition in assertion-value positions are **frozen: retention is not
promised**. They remain implemented and accepted today; this ruling neither
removes them nor changes their execution. Further support requires a concrete
use case and separate review, not expansion in anticipation of general needs.
Ordinary `from_parameter` references to a committed composed parameter remain
supported in requests and assertions; the frozen assertion form declares
`concat` directly in the assertion value.
See the [current contract](../SCENARIO.md#run-values-and-string-composition) and
[governance boundary](boundaries.md#composition-commitment-governance-status).

The rule governs value computation, not declared parameter data, parameter
overrides, or the existing run-value sources. It prohibits filling missing or
unusable evidence with fallback values; it does not remove explicitly declared
parameter values. Existing fixed-UTC time sources and their bounded offsets,
sequential actions, and explicit polling retain their implemented contracts.
This ruling authorizes no new time formatting, timezone operation, or other
transformation and makes no runtime or YAML-format change.

Any future proposal touching **no transformations, no branches, no loops, or
no JSONPath** must identify the affected constraint in its specification and
explicitly request a revision or exception with reasons. Ordinary feature
approval must not silently bypass that decision. Applicability must be checked
against concrete scenarios; missing capabilities are justified by those cases,
not by general-purpose completeness.

## Current priority

The [execution evidence follow-up](tasks/evidence-review-followup.md)
covers positive controls for object absence, local example evidence and
behavior-preserving extraction of validation and collection helpers.
Independent review and local acceptance passed. Submission is separate.

The execution diagnostics, declared checks and export work below reached
main in `cacfefd`. [Local Studio](tasks/studio-read-run-review.md)
followed in `36eb132`. Their earlier acceptance notes describe the local
gate at the time of review.

[Explicit execution and report export](tasks/execution-report-export.md)
was authorized on 2026-12-11. The CLI may now dispatch to a trusted host
chosen by the operator on a run command. This revises the earlier
declaration-only responsibility of the CLI. Validation stays offline.
Scenario files cannot designate hosts. Core has no product imports or
implicit CLI projection selection. See the [provisional, two-profile
exchange contract](report-export.md). Independent review and local
acceptance passed on 2026-12-12. Submission is separate.

[Execution exception diagnostics](tasks/execution-exception-diagnostics.md)
was authorized on 2026-12-11. The bounded repair passed independent
review and local acceptance. Submission is separate.

[Declared checks](tasks/declared-check-inventory.md) add provisional
positions and links to existing observations. Independent review and
local acceptance passed on 2026-12-11. The separate [aggregate
status options](tasks/report-status-options.md) await a maintainer decision.
No aggregate change is included.

The [browser departure-report repair](tasks/browser-departure-report.md) covers
an explicitly configured live page report and the loss of an optional background
response from a retired document. It preserves primary action evidence on reopen.

The [private-channel identity pilot](tasks/mattermost-channel-message-identity.md)
verified sending a post and rereading its server-assigned ID in a new document
in the same browser session. A pre-existing post with identical text remains
visible throughout the collision control. The [initial pilot
record](tasks/mattermost-channel-message-acceptance.md) retains the earlier
first-use onboarding blocker. The document-change repair was delivered in PR #60.

The maintainer approved [bounded background WebSockets](tasks/browser-background-websocket.md)
on 2026-11-21: opt-in same-origin connectivity for live page navigation, never
a substitute for action evidence. No declaration change, mock connection or
business UI acceptance is implied. Development, independent audit and local
acceptance passed; submission is a separate gate. See the
[verification record](tasks/browser-background-websocket-acceptance.md).
The task was subsequently delivered through PR #58 in main `d91cc4a`.

The maintainer approved [bounded background HTTP compatibility](tasks/browser-background-http-compatibility.md)
on 2026-11-17. The repair separates explicitly configured XHR/Fetch assets and
unassociated live JSON-array requests from primary action evidence. It changes
Python browser configuration and one fixed diagnostic notice, preserving YAML,
format 1, inclusion depth and business checks. Development, independent audit
and architect acceptance passed: 7085 full-suite tests and 5716 dev-only tests
per supported Python version. See the [verification record](tasks/browser-background-http-compatibility-acceptance.md).
The maintainer accepted delivery and separately authorized task-branch submission
and merge after green checks on 2026-11-17; actual publication and cleanup are
recorded in PR/main history. Non-HTTP transports and downloads remain outside
this task. Page business acceptance remains unverified.

The maintainer approved the [Mattermost API adoption and cost pilot](tasks/mattermost-api-pilot.md)
on 2026-11-16: six reviewed API scenarios on two pinned, unmodified releases,
an ordinary-HTTP comparison, bounded counterexamples and a page compatibility
gate. The finite execution panel is complete: 36 planned native runs, 12
independent audit runs and 12 ordinary-test runs passed. The unchanged browser
helper could not complete the normal page gate; UI business scenarios remain
unexecuted. See the [evidence and cost record](tasks/mattermost-api-pilot-acceptance.md).
Independent audit and architect acceptance passed on 2026-11-17; the maintainer
then accepted the delivery and separately authorized task-branch submission and
merge after green checks. Actual publication and cleanup belong to the associated
PR and main history. No core, declaration or browser capability was added. Further UI
capability and download work remain paused; this pilot does not establish general
maintenance savings.

The maintainer approved [browser single-file selection and submission](tasks/browser-single-file-upload.md)
on 2026-11-15. Pre-implementation binary capture, actual input and native click
association probes passed on the tested Chromium build; missing native file
segments remain an explicit refusal. Development, independent mechanism/core
and consumer audits, and architect acceptance passed: 6957 full-suite tests and
5612 dev-only tests per supported Python version. See the
[verification record](tasks/browser-single-file-upload-acceptance.md).
The authorized extension is select_file/file plus a click's
expect.request.files, preserving format 1, inclusion depth and assertions.
No automatic-upload, chooser, media rendering, streaming or private integration
is included. Task-branch submission and merge are authorized after acceptance
and green hosted checks; publication and cleanup are recorded in PR/main history.
This synthetic delivery does not establish actual product adoption.

The maintainer approved [fixed single-file API uploads](tasks/single-file-upload.md)
on 2026-11-10, including unchanged binary inputs within host-side size limits.
The bounded extension is `do.request.files`, preserving format 1, one-level
inclusion and current assertions. Frozen local assets, explicit API capability,
actual multipart receipt and later saved-byte reads are the delivery focus.
Development, independent core/consumer audits and architect acceptance passed:
6670 full-suite tests, 5425 dev-only tests per supported Python version, and 84
independent adversarial controls. See the
[verification record](tasks/single-file-upload-acceptance.md). Delivered through
PR #54 in main `492f0e3`, with eight branch/PR checks and four main jobs passing,
both task branches removed and the public main synchronized and clean.
That API-only delivery excluded page file selection, download, streaming and
private integration; browser selection has the separate authorization above.

The maintainer approved [bounded object-state waiting](tasks/object-state-polling.md)
on 2026-11-09. Optional `object_poll: {on_timeout: FAIL}` repeats only read-only
observations for one exact object identity after a single real action. Existing
format 1, inclusion depth, one-shot reads and request polling stay intact.
Concrete SQLite lock-timeout, resource-release and fresh-snapshot feasibility
passed before implementation. Development, independent audit and architect
acceptance passed: 6519 full-suite tests, 5274 dev-only tests per supported
Python version and 39 independent controls. See the
[verification record](tasks/object-state-polling-acceptance.md). Publication
is separately evidenced by the associated PR/commit history. No generic
cancellation, temporal logic, new assertion or private integration is authorized.

The maintainer approved [exact-ID object absence](tasks/object-absence.md) on
2026-11-09. This resumes the previously paused absence slice: one bounded
`backend_state.object_absent` assertion, reusing the existing read-only object
probe, format 1 and one-level inclusion. The accepted create / verify existence /
delete consumer distinguishes complete absence from query failure and missing
capability. No async waiting, broader selector, storage DSL, new report state or
private integration is authorized. Development, independent audit and architect
acceptance passed: 6384 full-suite tests and 5139 dev-only tests per supported
Python version, plus 82 independent controls. See the
[verification record](tasks/object-absence-acceptance.md). Task-branch delivery
is authorized after these gates; hosted checks, merge and cleanup belong to the
associated PR/commit history, not to the local acceptance claim.
Delivered through PR #52 in main `672f0c8`: eight branch/PR checks and four main
jobs passed, and both task branches were removed.

The maintainer approved [execution-evidence repairs](tasks/execution-evidence-repairs.md)
on 2026-11-08: strict passed properties, consistent state correlation, explicit
mock-intervention errors, bounded background diagnostic work and safe failure
causes. Whole-page uncaught errors retain their conservative policy, now made
explicit. This finite task preserves YAML, format 1, one-level inclusion and
business assertions. Development, independent core/browser audits and architect
acceptance passed on 2026-11-09: 6190 full-suite tests and 4945 dev-only tests per
supported Python version passed. See the [verification record](tasks/execution-evidence-repairs-acceptance.md).
Delivered through PR #51 in main `c9410f5`; eight branch/PR checks and four main
jobs passed, and both task branches were removed. Object absence was paused at
that delivery and is separately authorized above; private workspaces remain
outside scope. No general browser compatibility was implied by those repairs.

The maintainer approved [explicit Escape](tasks/ui-escape-press.md) on 2026-11-03:
close search suggestions while retaining typed input and focus. Real Chromium
feasibility passed before implementation: actual down/up, no keypress requirement,
preserved input/focus, wrong-focus refusal and synthetic-event distinction.
Development, independent audits and architect acceptance passed. The final
post-repair suite passed 6041 tests; dev-only Python 3.11/3.12 each passed 4834.
See the [verification record](tasks/ui-escape-press-acceptance.md), including the
rejected-popup stall and its independently checked owned-context cleanup repair.
Only literal Escape is added to the existing press shape; no new assertion,
format version, include depth, HTTP association or automatic focus repair.
Delivered through PR #50 in main `b3a828b`; eight branch/PR checks and four main
jobs passed, and both task branches were removed. The historical local test
counts above remain distinct from delivery evidence.
Object absence remains paused; private workspaces remain outside scope.

The maintainer approved [explicit UI hover](tasks/ui-hover.md) on 2026-11-02.
The real-browser feasibility gate passed before implementation: a pinned visible
target receives an actual pointer movement; hover traffic remains diagnostic and
cannot substitute for a following click. The bounded slice adds only hover with
a literal logical target and existing UI assertions, plus a checked delivery
receipt. Format 1, one-level inclusion and projection aggregation remain unchanged.
Development, independent core/browser audits and architect acceptance passed:
5839 full-suite tests, 4710 dev-only tests per Python version, 41 independent
core probes and 17 additional independent Chromium probes. See the
[verification record](tasks/ui-hover-acceptance.md), including the bounded
post-hover mock restriction and unchanged target-source hashes. Delivered through
PR #49 in main `1ae784d`; eight branch/PR checks and four main jobs passed, and
the task branches were removed. Hosted results remain separate from local acceptance.
Object absence remains paused; private workspaces are outside scope.

The maintainer approved the [runnable browser Flow consumer](tasks/browser-flow-consumer.md)
on 2026-11-02. This finite task uses the existing synthetic browser application
unchanged to create, update and read a record through one retained page. It adds
a DOM business-result mapping, four declarations and runnable positive/negative
controls, not a new Flow capability or YAML form. Live e2e is the selected
projection; no independent storage evidence or adoption benefit is claimed.
Development, independent review and architect acceptance passed: 5650 full-suite
tests, 4589 dev-only tests per supported Python version, 45 focused tests and six
independent browser probes. See the [verification record](tasks/browser-flow-consumer-acceptance.md).
Delivery completed through PR #48 in main `272dad7`: eight branch/PR checks and
four main jobs passed, both task branches were removed, and local main was clean
and synchronized. The historical acceptance counts above remain unchanged.
Object absence remains paused; private workspaces, core, browser support and the
target application were outside that change scope.

The maintainer approved the [ordered Scenario Flow specification](tasks/scenario-flow.md)
and its create/update/read expression on 2026-11-01. The authorized slice is a
linear Flow with shared parameter snapshots, atomic successful writes, failed-write
invalidation, mapped multi-user session continuity and hierarchical reporting.
It preserves format 1 and one-level include. Development, two independent audits
and architect acceptance passed: 5603 full-suite tests and 4552 dev-only tests on
each supported Python version. See the [verification record](tasks/scenario-flow-acceptance.md).
Submission and green-CI merge are explicitly authorized after these gates.
No branches, editor, automatic cleanup, object absence or private workspace access
are included. [FLOW.md](../FLOW.md) is the execution contract for this slice;
delivery evidence is recorded separately after verification. Delivery completed
through PR #47 in main `522e030`: eight final branch/PR checks and four main jobs
passed, and both task branches were removed. The final corrected hosted suites
executed 5605 full-suite tests and 4554 dev-only tests per Python version; the
historical local verification counts above remain unchanged.

The maintainer authorized [bounded test execution and stall diagnostics](tasks/test-execution-guard.md)
on 2026-11-01. This is a finite test-infrastructure task: identify the active
test/phase, retain diagnostics and enforce an external execution ceiling without
changing Scenario YAML, business checks or production deadlines. Development,
independent audits and architect acceptance passed: 5457 full-suite tests with
real Chromium, 4408 dev-only tests per supported Python version and 51 independent
guard controls. See the [verification record](tasks/test-execution-guard-acceptance.md),
including the observed cleanup defects and their corrections. Authorized hosted
delivery is evidenced separately by the task PR, exact main CI and branch cleanup.
The first main CI attempt after PR #45 stopped reporting progress and was
cancelled; the exact commit passed on retry. Its root cause remains unproven.
This task does not claim to repair that unknown cause or start another general
stabilization campaign. That task was delivered through PR #46 in main `5015e45`,
with required PR and main checks passing. Its subsequent text-only Flow assessment
was superseded by the explicit ordered-Flow authorization above. Object absence
stays paused and private workspaces remain outside scope.

The maintainer approved [Enter-triggered same-page form submission](tasks/enter-form-submission.md)
on 2026-11-01. A real-browser feasibility gate passed before implementation:
the actual native default submitter chain can be distinguished from programmatic
trusted submissions using pinned ownership and null invocation scopes. Keep
current YAML, format 1, one-level includes, core and ports unchanged. The product
must cancel its own navigation; no focus repair or API replacement is allowed.
Development, both independent audits and architect acceptance passed: 5400 full-
suite tests, 4351 dev-only tests per supported Python version, 55 independent
mechanism checks and 25 independent consumer checks. A discovered ordinary-click
regression was corrected and independently rechecked. See the
[verification record](tasks/enter-form-submission-acceptance.md). The authorized
task-branch submission, green PR/main checks and cleanup are recorded separately
by the associated PR/history. Delivery completed through PR #45 in main
`101585b`: eight branch/PR checks passed, all four main jobs were green after the
second attempt (only full-suite reran), and both task branches were removed.
The first main attempt's unexplained
stall and cancellation remain recorded, not treated as a passing attempt.
Object absence stays paused; Flow and native
document form submission are not added.

The maintainer approved [explicit Enter on an already focused input](tasks/ui-enter-press.md)
on 2026-11-01. Real Chromium feasibility probes established a bounded route for
trusted key callbacks and existing async ancestry, with controls for background
requests, nested synthetic events and transient focus theft. Implementation,
independent core/browser audit and architect acceptance passed: 5304 full-suite
tests, 4351 dev-only tests on each supported Python version, and independent
core/browser probes. See the [acceptance record](tasks/ui-enter-press-acceptance.md).
Authorized hosted delivery follows green PR/main checks and branch cleanup,
recorded by the associated PR and commit history. Delivery completed through
PR #44 in main `b6107be`, with eight branch/PR checks and four main jobs passing
and both task branches removed. Keep format 1 and one-level inclusion; add
only press/target/literal Enter, not general keyboard scripting. No automatic
focus repair, new assertion, object absence or Flow is part of this task.

The [bounded review follow-up](tasks/review-followup-20261031.md) was delivered
through PR #41 in main `19d5ef1`: pytest ignore handling, safe action diagnostics,
owned-snapshot/falsy-body validation, regression-test timing and selected Python
migration guidance. Eight branch/PR checks and four main jobs passed; task
branches were removed. Its historical acceptance record remains unchanged.

The [object-specific UI control selection](tasks/ui-object-target-selection.md)
task was delivered through PR #42 in main `f77450f`: optional click object_id,
explicit adapter capability and checked selection evidence. Eight branch/PR
checks and four main jobs passed; task branches were removed. Its two new neutral
consumers demonstrate the mechanism, not adoption benefit.

The maintainer approved [same-tab object navigation](tasks/same-tab-object-navigation.md)
on 2026-10-31, subject to a feasibility gate. Separate real-browser probes found
a reliable bounded route for a pinned anchor's default navigation and a trusted
click handler's synchronous location change. Keep current format 1 YAML, core
ports and one-level inclusion. New-document bootstrap requests remain background;
asynchronous navigation and broader browser flows are not included. Development,
independent browser/consumer audits and architect acceptance passed; the final
full suite has 5103 passing tests. See the
[acceptance record](tasks/same-tab-object-navigation-acceptance.md). Hosted delivery
uses the authorized PR/main CI and cleanup sequence, evidenced separately in the
associated PR and commit history. Delivery completed through PR #43 in main
`c3e750d`, with eight branch/PR checks and four main jobs passing and task branches
removed. Object absence remains paused; Flow is not part
of this task.

The [action-port expectation and ownership boundary](tasks/action-port-boundary.md)
was delivered through PR #36 in main `ee4691e`, after eight branch/PR checks and
four main jobs passed. It narrows action interfaces to execution inputs, with
mechanical tests protecting declaration and evidence ownership and no YAML change.
See its [verification record](tasks/action-port-boundary-acceptance.md) and bounded
[threat model](threat-model.md).

The maintainer authorized the bounded
[mapping-fidelity exercise](tasks/mapping-fidelity.md) on 2026-10-28, including
public submission after audit and acceptance. Its four fault classes distinguish
Scenario outcomes from separate sample-mapping checks; see the
[results](tasks/mapping-fidelity-acceptance.md). It adds no runtime capability,
YAML change or universal adapter certification. This finite exercise is not a
standing prerequisite campaign for future product-facing work.
The maintainer approved a narrow resumption of state evidence on 2026-10-28:
[read-only semantic object observation](tasks/object-state-observation.md), one
synthetic create/read flow and one SQLite implementation. Scenario declarations
retain business meaning; concrete queries stay in the adapter and core evaluates
the facts. Development, independent audit and local acceptance passed; the
maintainer separately authorized submission on 2026-10-29. Other storage channels and asynchronous consistency remain
deferred. The state slice was delivered through PR #38 in main `3a0b1a5`,
including the bounded browser-test budget follow-up. Flow execution semantics
remain a design question; the read-only review view is deferred behind browser
integration. No mapping language, general security framework or new report
status is authorized.

On 2026-10-30 the maintainer approved [bounded multi-origin browser HTTP](tasks/browser-multi-origin-http.md).
The task preserves Scenario YAML and separates connection, credential and evidence
permissions. Native browser CORS and request identity must remain observable;
unsupported streams and native async association are retained as explicit limits.
Implementation, independent audit and architect acceptance precede the separately
authorized submission/PR/main-check sequence. A fixed neutral consumer panel
measures actual results and adapter code, not general adoption benefit.

The multi-origin task was delivered through PR #39 in main `a14965a`; PR checks
and all four main jobs passed. Its native-await residual is the subject of the
separately approved [bounded invocation-association task](tasks/browser-native-await.md).
That task first requires real-browser feasibility controls; it does not change
Scenario YAML or authorize Flow, broader transports or target changes.

| Order | Task | State | Next gate |
| --- | --- | --- | --- |
| Accepted (implementation complete) | [Execution-evidence repairs](tasks/execution-evidence-repairs.md) | Strict passes, trace validation, mock intervention and bounded collection; no YAML change. [Verification](tasks/execution-evidence-repairs-acceptance.md): 6190 full-suite and 4945 dev-only tests per Python version passed. | Task-branch delivery authorized; hosted results are recorded in the corresponding PR/commit history. No additional scope approved. |
| Delivered | [Explicit Escape input operation](tasks/ui-escape-press.md) | UI-only cancellation, existing press shape and strict focus; independently checked rejected-target cleanup. [Verification](tasks/ui-escape-press-acceptance.md): 6041 full-suite and 4834 dev-only tests per Python version passed. | Delivered through PR #50 in main `b3a828b`; eight branch/PR checks and four main jobs passed, branches removed. |
| Delivered | [Explicit UI hover](tasks/ui-hover.md) | One real pointer movement, existing UI checks, no hover request evidence or automatic repair. [Verification](tasks/ui-hover-acceptance.md): 5839 full-suite tests, 4710 dev-only per Python version, independent core/browser audits passed. | Delivered through PR #49 in main `1ae784d`; eight branch/PR checks and four main jobs passed, branches removed. |
| Delivered | [Runnable browser Flow consumer](tasks/browser-flow-consumer.md) | One unchanged synthetic target, two frontend implementations, retained-page create/update/read, actual DOM checks and bounded fault controls. [Verification](tasks/browser-flow-consumer-acceptance.md): 5650 full-suite, 4589 dev-only per Python version, 45 focused tests and six independent browser probes passed. | Delivered through PR #48 in main `272dad7`; eight branch/PR checks and four main jobs passed, branches removed. No new declaration or core capability. |
| Delivered | [Ordered Scenario Flow](tasks/scenario-flow.md) | Shared snapshots, atomic writes/invalidation, mapped multi-user continuity and hierarchical reports. [Verification](tasks/scenario-flow-acceptance.md) retains the local results and hosted cleanup correction. | Delivered through PR #47 in main `522e030`; final hosted suites: 5605 full, 4554 dev-only per Python version, all checks green and branches removed. No branching/editor/object-absence expansion. |
| Delivered | [Bounded test execution and stall diagnostics](tasks/test-execution-guard.md) | Test-only supervision, phase diagnostics and bounded failure; 5457 full-suite tests, 4408 dev-only tests per Python version and 51 independent guard controls passed. [Verification and limits](tasks/test-execution-guard-acceptance.md). No production, Scenario, dependency or assertion change. | Delivered through PR #46 in main `5015e45`; PR and main CI passed, branches cleaned. The later Flow authorization is separate. |
| Delivered | [Same-page Enter form submission](tasks/enter-form-submission.md) | Native default submitter and owning-form association; exact Scenario/adapter reuse. Both independent audits and 5400 full-suite tests passed. [Checks and limits](tasks/enter-form-submission-acceptance.md). No core or YAML change. | Delivered through PR #45 in main `101585b`; eight branch/PR checks passed and four main jobs were green after the full-suite retry; branches removed. First main attempt was cancelled after an unexplained stall. No focus repair, native document submit, object absence or Flow. |
| Delivered | [Focused Enter operation](tasks/ui-enter-press.md) | Literal Enter, explicit driver capability, owned delivery receipt and reliable bounded request association. No focus repair. [Checks and limits](tasks/ui-enter-press-acceptance.md). | Delivered through PR #44 in main `b6107be`; eight branch/PR checks and four main jobs passed, branches removed. The separate form task extends only the documented same-page submission boundary. |
| Implemented and accepted | [Object-specific UI selection](tasks/ui-object-target-selection.md) | Optional click object_id with strict unique selection and receipt; format 1 and one-level includes unchanged. Two independent audits passed; 5032 full-suite tests and 4241 dev-only tests per Python version passed. [Results](tasks/ui-object-target-selection-acceptance.md) distinguish the two new synthetic consumers from adoption evidence. | Hosted delivery is recorded by the authorized task PR and main CI. Retain the current-document, strict-identity and unchanged-product boundaries. Object absence remains paused. |
| Delivered | [Verified review repairs](tasks/review-followup-20261031.md) | Collection, safe diagnostics, owned-snapshot/falsy-body validation and regression-cost fixes passed independent audit and architect acceptance: 4842 full-suite tests, 4133 dev-only tests per Python version. Selected Python migrations now have a history-linked entry point. | Delivered through PR #41 in main `19d5ef1`; eight branch/PR checks and four main jobs passed, branches removed. |
| Delivered | [Bounded native-await association](tasks/browser-native-await.md) | Independent mechanism/consumer audits and local architect acceptance passed again on 2026-10-31 after a background-communication fix: 4790 full-suite tests, 4081 dev-only tests per Python version, and both unchanged consumer implementations passing. [Results](tasks/browser-native-await-acceptance.md) retain the bounded evidence limitations. No declaration changes. | Delivered through PR #40 in main `4a4b8af`; eight final branch/PR checks and four main jobs passed, branches removed. Unsupported or missing ancestry cannot pass by inference; broader transports and Flow remain separate proposals. |
| Delivered | [Bounded multi-origin browser HTTP](tasks/browser-multi-origin-http.md) | Independent audit and architect acceptance passed on 2026-10-30: 4725 full-suite tests, 4059 core tests per supported Python version, and a complete 100-unit comparison. [Results](tasks/browser-multi-origin-http-acceptance.md) retain the historical native-async association limit. No declaration changes. | Delivered through PR #39 in main `a14965a`; PR checks and four main jobs passed, both task branches removed. Broader browser compatibility and adoption benefit remain unverified. |
| Delivered | [Read-only object-state observation](tasks/object-state-observation.md) | Approved `backend_state.object_field_equals` expression implemented with separate read-only SQLite snapshots. Independent audit and local architect acceptance passed: 222 new cases, 4541 full-suite tests and 3964 core tests per Python version. [Results](tasks/object-state-observation-acceptance.md) distinguish actual storage checks from API responses and limit the claim to the tested integration. | Delivered through PR #38 in main `3a0b1a5`; PR checks and four main jobs passed and branches were cleaned up. Other storage channels, async observation and real-product validation are not included. |
| Delivered | [Mapping fidelity and counterexamples](tasks/mapping-fidelity.md) | Independent audit and local architect acceptance passed on 2026-10-28: 13 panel tests, 4319 full-suite tests, 3742 core tests per supported Python version. [Results](tasks/mapping-fidelity-acceptance.md) distinguish actual Scenario passes from failed mapping checks. No production or YAML change. | Present in main `52332e7`; the authorized task PR records hosted delivery. Stop after the fixed panel; preserve these test controls rather than starting a general conformance campaign. |
| Delivered | [Action-port expectation and ownership boundary](tasks/action-port-boundary.md) | Delivered through PR #36 in main `ee4691e`; eight branch/PR checks and four main jobs passed, task branches cleaned up. [Local verification](tasks/action-port-boundary-acceptance.md): full sequential suite 4306 passed; core suites 3729 passed each. | Preserve action-input, evidence-ownership and threat boundaries. Mapping fidelity is a separate finite exercise. |
| Delivered | [Scoped unique values and explicit literal parameters](tasks/scoped-unique-values-literal-parameters.md) | Approved source/projection/include isolation and explicit literal rules implemented; independent audit passed. Full sequential suite: 4257 passed; fresh Python 3.11 and 3.12 core suites: 3686 passed each. Format 1, one-level inclusion and authentication behavior remain. | Delivered in main `bb9c680`; historical local results remain distinct from hosted delivery evidence in the task PR. |
| Delivered | [Run-value boundary review](tasks/run-value-boundary-review.md) | Specific offset diagnostics and delivery-status wording corrected; shared-target collision controls added. Historical independent audit passed; 4194 full-suite and 3624 fresh core tests passed. | Preserve these corrections; delivered with the scoped-value submission in main `bb9c680`. The scoped-value task addresses the recorded design limits. |
| Delivered | [Browser observation of ordinary form requests](tasks/browser-form-request-observation.md) | Delivered through PR #34 in main `85bb13d`; see the [historical independent audit and local acceptance](tasks/browser-form-request-observation-acceptance.md). Scenario syntax, core and ports are unchanged. | Preserve actual request evidence and form-decoding boundaries. |
| Delivered | [Run-relative UTC time parameters](tasks/run-relative-time.md) | Delivered through PR #33 in main `f155ad5`; see the [historical independent audit and local acceptance](tasks/run-relative-time-acceptance.md). Format 1 and one-level inclusion remain. | Preserve the approved time contract. Adapter-conformance features, Flow and satellites remain deferred. |
| Delivered | [Run values and bounded string composition](tasks/run-values-concat.md) | Delivered through PR #32 in main `50996af`; eight branch/PR checks and four main jobs passed. See the [historical resumed acceptance](tasks/run-values-concat-acceptance.md#resumed-verification-2026-10-24). | Runtime acceptance remains unchanged; the [2026-10-27 R1 decision](#maintainer-decision-r1-revision-2026-10-27) limits the composition commitment to parameter-level literals and parameter references. Time parameters have a separate approved task. |
| Delivered | [Two paths reusing one reviewed Scenario](tasks/scenario-path-reuse-verification.md) | Delivered through PR #31 in main `ac71abf`; eight branch/PR checks and four main jobs passed. See the [historical local acceptance](tasks/scenario-path-reuse-acceptance.md). No core or YAML-language changes. | Preserve reviewed caller wiring and evidence boundaries. No Flow implementation or measured review-cost benefit is claimed. |
| Delivered | [Execution and authoring boundary hardening](tasks/execution-boundary-hardening.md) | Delivered through PR #30 in main `14a7f88`; eight branch/PR checks and four main jobs passed. See the [historical local results](tasks/execution-boundary-hardening.md#local-acceptance) and [separate submission authorization](tasks/execution-boundary-hardening.md#subsequent-submission-authorization). No new capability or format version. | Preserve authoring, evidence and failure boundaries. |
| Delivered | [Bounded stabilization](tasks/stabilization-20261018.md) | Delivered in main `786b5ba`. All four groups passed independent audit, architect acceptance and maintainer review before separately authorized submission; see the [historical local results and authorization](tasks/stabilization-20261018-consistency.md). No declaration or runtime changes. | Preserve the original measurements; the task PR supplies hosted CI evidence, not the local acceptance record. |
| Delivered | [Response numeric and list length checks](tasks/response-numeric-length-checks.md) | Delivered in main `936c50a`; see the [historical local acceptance record and subsequent delivery note](tasks/response-numeric-length-checks-acceptance.md). Format 1 and the existing structure retained. | Preserve strict numeric, list and evidence boundaries. |
| Delivered | [Bounded response member references](tasks/response-member-references.md) | Delivered through PR #27 in main `75db346`; see the [local acceptance record](tasks/response-member-references-acceptance.md). Format 1 and the existing structure retained. | Preserve selection, evidence and use-site boundaries. |
| Delivered | [Complete response-field equality and inequality](tasks/response-field-comparison.md) | Delivered through PR #26 in main `b7996c4`; see the [local acceptance record](tasks/response-field-comparison-acceptance.md). Format 1 and the existing structure retained. | Preserve the selected-field evidence boundary. |
| Delivered | [Business request headers and response-header checks](tasks/business-http-headers.md) | Delivered through PR #25 in main `73b356f`; see the [local acceptance record](tasks/business-http-headers-acceptance.md). Format 1 and the existing structure retained. | Preserve the accepted header-evidence boundaries. |
| Delivered | [Mixed anonymous users and included-user mappings](tasks/anonymous-users-inclusion.md) | Delivered through PR #24 in main `0c14865`; see the [local acceptance record](tasks/anonymous-users-inclusion-acceptance.md). Format 1 and one-level inclusion retained. | Preserve user/session isolation and explicit complete mappings. |
| Delivered | [Explicit request query parameters](tasks/request-query-parameters.md) | Delivered through PR #23 in main `68af23a`. Approved five-step example, actual browser query checks, format 1 and existing assertion vocabulary retained. | Preserve the accepted query and evidence boundaries. |
| Delivered | [Response-based rejection evidence](tasks/response-rejection-evidence.md) | Delivered through PR #22 in main `eaca8cb`. Approved four-step example; no new vocabulary or runtime semantics. | Preserve the accepted response-evidence boundary. |
| Delivered | [Scenario users and current sessions](tasks/scenario-users-sessions.md) | Delivered through PR #21 in main `b2fdab2`. Its original single-user child restriction was extended by the delivered mixed-user task in `0c14865`. | Preserve identity, session, evidence, and one-level boundaries. |
| Delivered | [Continue after assertion failures](tasks/assertion-failure-continuation.md) | Delivered in main `95ba66d`; ordinary assertion failures continue, explicit leaf stop retained. | Preserve the approved execution boundary. |
| Delivered | [Exact HTTP response status assertions](tasks/http-status-assertions.md) | Delivered through PR #19 in main `d2a5ed9`; eight branch/PR checks and four main jobs passed. | Preserve the approved `status_equals` / `status_in` expression. |
| Delivered | [Shared Scenario change-impact review](tasks/scenario-impact-review.md) | Delivered on main in `67ce17f`; current YAML and execution unchanged. | Preserve read-only inspection, pin, and review boundaries. |
| Delivered | [Scenario reuse walkthrough](tasks/scenario-review-exercise.md#follow-up-minimal-reuse-walkthrough) | Delivered in `967af3c`; review-cost comparison remains optional and unmeasured. | Use existing expression; no new language feature implied. |
| Delivered | [Named Scenario results](tasks/scenario-named-results.md) | Delivered on main in `f5d258a`: multiple explicit result names, one-level inclusion. | Measure review friction without expanding the language. |
| Delivered | [Scenario inclusion](tasks/scenario-include.md) | Delivered with named results in `f5d258a`; original same-actor boundary is superseded by the separately approved user/session task. | Preserve one level, pins, and caller-review boundaries. |
| Delivered | [Browser adapter support](tasks/browser-adapter-support.md) | Delivered on main in `9bebfa7`. | Preserve the accepted support and evidence boundaries. |
| Delivered | [Action-oriented Scenario format](tasks/scenario-action-format.md) | Delivered on main in `9900820`; workbench withdrawn. | Preserve the accepted expression and execution contract. |
| Delivered | [Bounded response collection assertions](tasks/response-collection-assertions.md) | Delivered on main in `9900820`. | Preserve bounded matching and evidence semantics. |

The maintainer approved the explicit do.request and polling form, and subsequently
the bounded collection expression. Those two tasks have been delivered on main.
Browser support, inclusion, and named results have subsequently been merged.
The approved expression remains the basis of execution;
implementation convenience must not silently change its meaning.

The approved numeric/length slice checks finite numeric response bounds and
actual list-length bounds, using the existing reference mechanisms. It preserves
strict equality, rejects coercion and keeps missing/wrong-type current values,
invalid evidence and unavailable dependencies distinct. The Documents pagination
example and independent Records consumer must check actual lists even when a
reported count appears correct. No arithmetic, automatic pagination, broader
schema engine or private-product migration is included.
Final regression passed 3419 tests with real Chromium, no skips and one existing
warning; a fresh dev-only environment passed 2943 with one optional Demo
collection skip. Independent audit passed without unresolved findings. Local
acceptance does not itself establish publication or hosted CI. The slice was
subsequently committed in `936c50a`, present in main. This Git-history check does
not independently reverify hosted CI.

The approved member-reference slice reads a literal dictionary key or a field
from exactly one matching observed list member. Whole-field references remain
unchanged. It does not add recursive paths, automatic pagination, result-interface
changes or deeper inclusion. Missing, ambiguous, null or unusable selected values
block the consumer before action rather than selecting a first row or a default.
The Records create/list/update/read example and independent Documents behavior
exercise real observations; no private-product migration is included. Final
regression passed 3029 tests with real Chromium, no skips and one existing warning;
fresh dev-only regression passed 2598 with one optional Demo collection skip.
Independent audit's contract use-site finding was fixed and independently
retested. Its local acceptance record remains historical. The slice was
subsequently delivered through PR #27 in main `75db346`; all eight branch/PR
checks and all four post-merge main jobs passed.

The approved comparison slice extends response `field_equals` to complete
objects/lists and adds `field_not_equals`. Both require usable evidence; missing
fields cannot satisfy inequality. It preserves one-level inclusion, users,
sessions and failure continuation. The approved creator-read/peer-refusal/read
example compares the selected normalized content, not all stored state or raw
HTTP responses. Public synthetic Records and Documents consumers and real
browser controls passed. Final regression passed 2727 tests with real Chromium,
no skips and one existing warning; isolated dev-only regression passed 2354 with
one optional Demo collection skip. Independent review's unrelated-field copying
finding was fixed and retested. No private-product migration is included. Local
acceptance does not itself establish publication. The comparison slice was
subsequently delivered through PR #26 in main `b7996c4`; PR checks and all four
post-merge main jobs passed.

The accepted header slice checks declared business headers against actual API
and browser observations, and selected response headers against complete raw
pair lists. It preserves duplicates and distinguishes unknown evidence from
absence. The approved retry/read example and a separate Documents consumer catch
duplicate creation even when a defective retry echoes the original ID. Final
regression passed 2408 tests with real Chromium, no skips and one existing warning;
fresh dev-only regression passed 2073 with one optional collection skip. Two
independent findings concerning polling aggregation and observed-header error
privacy were fixed and retested. A subsequent CI failure exposed delayed mock
response-header collection; deterministic regression, independent audit and full
local reruns passed after correction. This is synthetic capability evidence, not
production adoption or universal packet-level capture. The acceptance record
does not substitute for the subsequent PR, merge and hosted CI checks. The slice
was subsequently delivered through PR #25 in main `73b356f`; PR checks and all
four post-merge main jobs passed.

The accepted query slice exposes per-request filters and pagination values in
the existing request mapping. Actual browser URLs supply observed evidence;
expectations cannot fill it in. The approved synthetic Documents example and
real Chromium/reference-transport controls passed 179 focused tests plus 33
independent probes. Full regression passed 1784 tests with one existing warning
and no skips; isolated dev-only regression passed 1574 with one optional Demo
collection skip. See the [local acceptance record](tasks/request-query-parameters-acceptance.md).
No adoption claim follows from local acceptance. The query slice was subsequently
delivered through PR #23 in main `68af23a`; its acceptance record remains a
historical record of the pre-submission checks.

The accepted mixed-user slice adds `anonymous` to declared participants and complete
`with_users` mappings for multi-user leaf children. Named and anonymous contexts
must remain isolated, anonymous execution must not authenticate, and child
assertions and session rules must remain unchanged. Public Documents callers
exercise both peer and anonymous refusals under the same pinned child, while
separate exact checks preserve the different 403/401 obligations. This is not
deeper nesting, automatic approval propagation, or evidence of review-cost savings.
Final regression passed 1978 tests with real Chromium, no skips and one existing
warning. Fresh dev-only regression passed 1737 with one optional Demo collection
skip. Independent audit's malformed-parent impact finding was fixed and retested;
there are no unresolved findings. The slice was subsequently delivered in main
`0c14865`; the local acceptance record retains its pre-submission statements.

Exact recorded HTTP status is now delivered. It addresses a
publicly reproducible distinction between transport status and normalized
business success. It does not identify why a request was rejected or establish
authorization correctness. Public Demo and Documents examples supply independent
synthetic consumers; no private source material or measurements are included.
The separately approved continuation task now changes ordinary assertion failure
to continue by default, with optional leaf `on_failure: stop`; all execution
errors and skips still stop this first slice. Missing response dependencies
block their consumers, not unrelated steps. The maintainer explicitly retained
`schema_version: 1`: unchanged declarations therefore require review against the
new engine semantics, not a claim of behavioral compatibility. Multi-user work
has been delivered under its separately approved specification. Runtime presentation work is deferred while these expression and
execution boundaries take priority. Each task is introduced with its intended
use cases; changed YAML is shown to the maintainer before submission.

The approved user/session slice now passes 1548 full regression tests with real
Chromium and one existing dependency warning, and 1401 isolated dev-only tests
with the optional Demo collection skipped. Independent audit passed, including
identity and Recorder tampering controls. The public Documents target exercises
actual owner/peer access and permission changes; browser tests separately exercise
context/session isolation. These are synthetic capability checks, not evidence
of real-product adoption. Current YAML and reference adapters are explicitly
migrated; historical measurements are not rewritten. See the
[local acceptance record](tasks/scenario-users-sessions-acceptance.md).
No submission or private Scenario migration is authorized by this local result.
The maintainer subsequently accepted the task and separately authorized its
public submission on 2026-10-17. Historical local acceptance retains its original
pre-submission statements; the task PR supplies publication, merge, and CI
evidence. Private workspaces and private Scenario migration remain out of scope.

The accepted bounded task uses existing response assertions to distinguish
an explicit ownership refusal from invalid sessions, invalid input, and absent
or different refusal reasons. Its four-step public Documents example and
negative controls do not add a rejection taxonomy, change the Scenario language,
or establish independent evidence of an internal authorization decision. See
[response-based rejection evidence](tasks/response-rejection-evidence.md).
Its 57 added controls and 16 additional independent probes passed; full regression
passed 1605 tests with real browser execution, no skips, and one existing warning.
The isolated dev-only suite passed 1458 tests with the optional Demo collection
skipped. See the [local acceptance record](tasks/response-rejection-evidence-acceptance.md).
Submission was explicitly authorized contingent on these gates; local acceptance
does not itself claim that publication or hosted CI has finished.
The task was subsequently delivered through PR #22 in main `eaca8cb`; its local
acceptance record retains the original pre-submission status.

The delivered query task declares filtering and pagination per request and checks
the query actually emitted by a browser. The approved Documents example creates
three records visibly and follows a response-derived cursor in an explicit
second-page step. Contract remains response compatibility over verified backend
recordings, not an independent query witness. Maintained search declarations
are migrated explicitly; no automatic pagination or new assertion vocabulary
is introduced. Synthetic Documents and Demo coverage cannot establish real-product
adoption. Independent audit and architect acceptance passed before the separately
authorized PR #23 submission. Private-workspace work remains out of scope.

Continuation acceptance passed 1426 full regression tests with real Chromium,
no skips, and one existing dependency warning; the isolated dev-only suite passed
1282 with one optional Demo collection skip. Independent review passed 571
focused checks, including 27 additional probes. Malformed normalizer output and
port/nested-wait timeouts cannot masquerade as ordinary failed assertions.
Current examples remain format 1; historical declarations and measurements were
not rewritten. See the [local acceptance record](tasks/assertion-failure-continuation-acceptance.md).
The maintainer subsequently accepted the task and separately authorized
submission on 2026-10-17. Historical local acceptance retains its pre-submission
statements; the task PR supplies publication, merge, and CI evidence. This does
not authorize expansion into multi-user behavior.

The local status-assertion implementation passed independent audit, 1337 full
regression tests with real Chromium and one existing dependency warning, and
1197 isolated dev-only tests with the optional Demo collection skipped. Public
Documents examples demonstrate 201 creation, empty 204 deletion, and a rejection
whose status alone changes from 422 to 500 while its body is unchanged. These
checks establish the bounded capability, not real-product adoption or rejection
mechanism assurance. See the [acceptance record](tasks/http-status-assertions-acceptance.md).
The maintainer subsequently confirmed `status_equals` and `status_in` and
separately authorized submission on 2026-10-17. Historical local acceptance
retains its pre-submission statements; the task PR supplies publication and CI
evidence. No subsequent execution-policy change is authorized by that submission.

The retained local cutover includes core execution, reference adapters,
maintained examples, and their documentation. On 2026-10-13 the maintainer
requested removal of the authoring workbench, its dedicated tests, and guide.
Frontend/e2e product execution and real-browser product tests remain in scope;
removing an editor does not remove a projection. Post-removal local regression
passed 647 tests with real Chromium execution and no skips; the only warning is
an existing dependency deprecation. These are engineering checks, not evidence
of usability or real-product adoption.

Local acceptance is not a release; the task's PR and CI supply submission evidence.
The cutover intentionally rejects old declarations. Existing non-public adapters,
scenarios, and historical evidence have not been migrated by this task.

Core capability work now takes priority over graphical authoring. The approved
collection task addresses the first-item reduction in the public documents
normalizer: expose the observed collection and keep member selection and
comparison in core. `collection_matching_count` preserves the approved Scenario
structure, evaluates strict same-member matching, rejects malformed evidence,
and is reused by response checks, polling, and contract. The executable contract
and reference example are updated. Independent regression passed 767 tests with
real Chromium execution and one existing dependency warning. A separate isolated
core-only installation passed 744 tests with the optional demo collection skipped.
Target-not-first and changed-target negative controls verify the bounded behavior;
they do not establish real-product adoption value.

A bounded real-use maintenance exercise remains necessary to test authoring,
review, execution, and diagnosis cost after capability changes. Its scope and
evidence require separate approval. Passing demo tests alone will not establish
adoption value, requirement completeness, or low maintenance cost.

Cross-version maintenance work is deferred pending meaningful target changes.
The delivered browser-support task supplies optional reusable browser support:
single-action execution, supported fetch/XHR request association, bounded
collection waits, and owned-resource cleanup. Existing YAML and core ports stay
unchanged. Public Demo code and independent synthetic pages are its sources and
test targets. No private adapter or product evidence is included, and synthetic
test success must not be presented as real-product adoption or maintenance savings.

Browser support acceptance passed 863 regression tests with no skips and one
existing dependency warning, including 81 real-browser support tests. Independent
audit passed 96 browser and offline support checks. An isolated core-only install
passed 759 tests with the optional Demo collection skipped; wheel installation
and lazy imports passed without Playwright. All 11 maintained Scenario files
validated unchanged. The Demo now uses the shared helper, while core files,
ports, declarations, and the Demo application remain unchanged. Supported and
unsupported browser behavior is documented in the [usage guide](browser-support.md).

The bounded Scenario inclusion task was locally accepted and is now delivered: one-level static
composition with identical actors, explicit parameter wiring, and parent-sidecar
content pins. The child executes in the current run; a pin is not proof of human
approval, and child review does not approve arbitrary caller arguments or whole
parent requirements. Public demo controls compare included and independently
authored flat flows. Final regression passed 1009 tests with real Chromium and
one existing dependency warning; the isolated dev-only environment passed 896
tests with optional Demo collection skipped. Independent audit passed, including
runtime value-use checks and failure blocking. All three frozen backend faults
were detected by baseline flat, candidate flat, and candidate include controls.
See the [local acceptance record](tasks/scenario-include-acceptance.md) for commands,
file scope, observations, and limits. Human review-cost improvements remain
unmeasured. Inclusion and named results were delivered together through PR #16
in main commit `f5d258aa68af64c7792b7e09d583292fd482788c`. All eight branch/PR
checks and all four post-merge main jobs passed. Historical local acceptance
records retain their original pre-submission status.

The subsequent named-results slice is also delivered. Children explicitly
name observed response fields under `results`; callers use `result` and no longer
depend on child-internal step names. It compiles into the same response bindings,
with no extra runtime call layer or new adapter/port behavior. One-level,
same-actor, exact sidecar pinning remains. A child internal rename still changes
its pin even when caller YAML stays unchanged. Full regression passed 1101 tests
with real Chromium and one existing dependency warning; isolated core-only
verification passed 987 tests with optional Demo collection skipped. Independent
audit passed 228 focused and 10 real Demo tests, plus adversarial probes. The
three fixed backend faults and their passing neighbors retain the original
observations; historical measurements were not overwritten. See the
[named-results acceptance record](tasks/scenario-named-results-acceptance.md).
The original same-actor behavior above records that historical delivery. The
user/session task replaced it with a single-user child alias mapped to the
effective parent user. The separately approved mixed-user task now adds complete
maps for multi-user leaf children without permitting deeper nesting.
Historical task specifications and measured outcomes remain
records of their original engine. Current executable review-exercise YAML and
sidecar pins are explicitly migrated to `users`; that migration does not recreate
the historical measurements or imply renewed human approval.
No review-cost or real-product adoption improvement is claimed, and no private
Scenario migration or multilevel inclusion is authorized.

The bounded exercise prepared three independent changes to the same public
Demo create/update/read flow, with paired flat and included declarations. It
checks the review materials technically before asking a person to review them.
Normal execution, fault-control results, human review correctness, and human
effort remain separate observations. No private product evidence, deeper nesting,
new YAML syntax, or review UI is part of this exercise. Independent focused checks passed
45 tests; full regression passed 1146 with one existing warning and no skips.
See the [preparation acceptance](tasks/scenario-review-exercise-acceptance.md).
The [human review packet](review-exercise/README.md) remains an optional,
unmeasured comparison, not a blocker to further work. Its original cases and
technical evidence are preserved; no review answers or timings are inferred.
The accepted follow-up is a [minimal create/read reuse walkthrough](../examples/scenario-reuse/README.md)
using the approved expression and existing Demo. It explains which unchanged
child review can be reused across callers and which caller decisions still need
review. Its exact approved YAML/pin and real Demo execution passed six added
checks; independent combined verification passed 51 tests, and full regression
passed 1152 with one existing warning and no skips. No general human-effort
saving is established by that walkthrough. The 28-file delivery was submitted
through PR #17 and merged in `967af3c4f96a8b5ebbf1e12f624aa1b789698b2b`.
All eight branch/PR checks and all four post-merge main jobs passed; task branches
were removed and main synchronized. No private workspace was accessed.
Historical local acceptance retains its original pre-submission statements.

Read-only shared-child impact inspection is now delivered: explicit
old/current child inputs, a bounded caller directory, structural differences,
caller wiring and named-result use, with unknown evidence shown explicitly.
The command does not refresh pins, infer approval, change YAML or runtime
semantics, or claim review-cost savings. Independent verification passed 90
focused and adversarial checks; final full regression passed 1217 tests with
real Demo execution, no skips and one existing dependency warning. A deep-tree
inspection failure found by audit was repaired and independently rechecked.
See the [usage guide](impact-review.md) and
[acceptance record](tasks/scenario-impact-review-acceptance.md). The accepted
changes were submitted through PR #18 and merged in
`67ce17f8855f976d138ee84e34e2df5fdde31cbe`; all eight branch/PR checks and four
post-merge main jobs passed. Historical local acceptance retains its original
pre-submission statements.

## Scenario composition and ordered Flow

The maintainer confirmed the [bounded two-path specification and deletion parent](tasks/scenario-path-reuse-verification.md)
and authorized local development and review. Existing create/read,
create/update/read and change-impact tooling are reused, not rebuilt or counted
as new capabilities. That historical task did not authorize Flow implementation.

The [two-path local acceptance](tasks/scenario-path-reuse-acceptance.md) now
verifies the existing composition on actual Demo HTTP, including retained objects,
separate creation evidence and caller-impact inspection. These two paths require
no new Flow language. Human review time and quality remain unmeasured; a further
composition proposal needs a concrete gap rather than this example's green tests.

The 2026-11-01 assessment clarified a different requirement: a complete business
execution must preserve sessions and application context across distinct named
Scenarios, with shared Flow parameters and three-level localization. Independent
parent runs do not provide that continuity. The maintainer approved the bounded
[linear Flow](tasks/scenario-flow.md), not the earlier prospective tree design.

Each directly scheduled Scenario may still contain one ordinary include. There
is no nested Flow or additional include depth. Public child results remain the
include interface; shared writes belong to the scheduled Scenario boundary.
Source pinning includes transitive sidecar identity. Review reuse covers unchanged,
applicable internals, not caller mappings, shared writes or the overall obligation.
No measured review savings or automatic approval propagation is claimed.

Tree branching, execution of a shared prefix once versus once per path, joins and
parallel scheduling remain unapproved. They must not be inferred from linear Flow.
Automatic session renewal and target-state reset are not hidden accommodations.
Existing run-unique and fixed-UTC time semantics remain bounded: unique sources
are per invocation and live projection, while the Flow owns a shared UTC base.

Graphical Scenario authoring, deeper or dynamic Scenario composition, intent hierarchies,
cryptographic approval infrastructure, automatic approval propagation, and
general-purpose temporal or schema engines
remain deferred ideas, not queued implementation tasks. The linear Flow slice
above does not authorize them. Reconsider only when a specific use case and
evidence justify the added scope.

## Delivery gates

For each task: specification and explicit authorization → development →
independent audit against that specification → architect acceptance → a
separately authorized submission. Implementation or audit success does not
authorize staging, committing, pushing, or merging. Submission must follow the
repository's working agreement and required CI; this index does not bypass it.

Future task commits should include a short body stating the concrete reason,
the important behavior or boundary, actual validation, and the public task
document path. Keep details in that document and the PR; neither a subject nor
a document link alone explains the change. This is a submission convention, not
a new commit hook, release guarantee or authorization to rewrite public history.

Record what was actually checked. Declaration validity, human approval,
execution success, and a release decision are different claims. In particular,
execution success does not prove every business obligation has sufficient
evidence, and multiple checks on the same source do not make that source
independent.

## Public information review

Public task material must be product-neutral and have an explainable source:
public code and documentation, explicitly approved neutral requirements, or
independently constructed synthetic examples. Material derived from non-public
discussions requires a fresh, scoped review and maintainer approval before
publication; replacing names alone is not sufficient sanitization. Non-public
source records and evidence remain outside this repository.

Before submission, review the complete public diff and its provenance, including
comments, configuration, CI filters, scripts, tests, examples, filenames, and
links. Review commit messages and pull-request text as well. Do not encode
private organization or product names in a public denylist or CI filter: that
filter itself would publish them. Exclude private paths, evidence, credentials,
and unapproved measurements. Repository hygiene checks are supplementary;
passing them does not prove information-source neutrality.
