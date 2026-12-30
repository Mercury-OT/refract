# Execution evidence follow-up

Baseline `36eb132`. The maintainer requested verification and correction of
remaining issues. This scope uses the public interfaces, public examples,
synthetic observations and the approved object-presence decision. All changes
require independent review and local acceptance. Submission is separate.

## Object absence contract revision

Revise the zero-match rule in SCENARIO.md and the original runtime matrix.
An absence check needs a positive mapping control before an empty observation
can count. No new declaration, status, automatic query or adapter method.

- Track complete, unambiguous hits for a backend-state `object_field_equals`
  lookup. The observation establishes existence even if its field was absent
  or unequal. Keep that check's actual result. A status code, a UI object,
  a span or a hit on an absence-only probe never supplies the control.
- Scope the record to one invocation of one execution projection with its
  single object probe. Match the validated, nonblank `ObjectStateFacts.source`
  string exactly and the exact semantic object type. No case folding, guessed
  equivalence, persistence or adapter mutation. Keep only these keys. Use
  observed order, including prior observations in the same step. No later
  observation retroactively validates an earlier one.
- Share between explicit requests and live page actions in that execution,
  across includes, sessions and ordered Flow nodes. Isolate new runs and
  backend from e2e. Frontend and contract still do not query storage.
- One hit contradicts absence even without a control. A complete zero without
  control is an evidence ERROR, never a positive check or a retryable business
  mismatch. Keep the snapshot, previous completed checks, declared positions
  and a fixed, value-free reason. Preserve the normal error, blocking and
  polling policies. Invalid, incomplete and ambiguous reads remain errors.
  A missing probe remains a visible degradation.
- A different ID is valid for a rejected create with a known ID. A prior
  read of the same ID remains preferable for deletion. This rule cannot
  detect a mistyped ID or authenticate a probe's source label or completeness.
  Both shipped consumers, the synchronous and asynchronous delete examples
  in examples/sqlite_records, already check existence. No tracked YAML needs
  changing. External absence-only callers must add a genuine positive read.

Exercise both projections, mixed checks, source and type changes, repeated
runs, rejected creation, polling and timeouts, actual storage controls, UI
and API in e2e, inclusion and Flow reuse. Revise old zero-only expectations
explicitly. Retain action counts and successful controlled deletion coverage.

## Local example evidence

- Replace automatic dataclass step dumps in the example API runner and
  offline controls with the same positive selection as ordinary report
  export. Keep explicit, restricted recordings and run bindings required for
  offline replay separate and documented as local-only. Reject unreviewed
  detail, exception class text and sensitive step fields. Do not run a live product.
- Keep the native result authoritative. Isolate the page examples' extra
  checks as experimental audits. For both pinned non-polling e2e plans,
  reconcile the complete ordered steps and each core-declared position
  against its own successful check link exactly once. A same-named duplicate,
  missing, unlinked or foreign check cannot replace the required one.
  Preserve the action without assertions. Keep separate identity, new document,
  physical transport, continuity and completeness evidence. Remove unnecessary
  copies of declared data when the approved template is available.
- No relaxation of an existing pilot gate. The externally supplied edit
  declaration has only a pin here. Retain its conservative cross-checks
  pending review against those exact bytes. Never reconstruct or repin it.
  Use public templates and synthetic negative controls for all tests.

## Limits and acceptance

Keep the current aggregate status policy, response normalizer port, causal
attribution, Flow ordering, network policy, report formats and declaration
vocabulary. Clarify author guidance on business outcomes, asynchronous
rendering and existential spans. No new GUI, raw traces, new transports,
concurrency model, generator or external study. Measure complexity with
Radon 6.0.1 on Python 3.12. The five monitored functions must not grow.
Check focused negative controls, core-only and full suites, packaging lock,
litmus, hygiene, diff and source boundaries.

## Separate mechanical cleanup

Reduce nesting in the five measured functions with internal helpers only.
Keep parser validation order and error text, inclusion and reference scope,
preflight order, accepted traffic and mock-consumption commit points, action
phase, exception classification, cleanup and route defaults intact. No new
capability in these paths. Keep object-observation context plumbing distinct
from the extracted code. Review the extraction against the baseline and
run the full suite including real browser controls. Compare Radon default
`cc_visit` results for the original functions and inspect helper scores so
that a large function is not simply renamed.

## Verification notes

The baseline already sanitizes driver exceptions, records declared checks
on failed execution and supports explicit command-line runs and versioned
exports. Regressions exercise those paths without changing the core export
contract. The local example scripts had a separate disclosure path through
automatic dataclass serialization. The example and comparison harnesses
now use bounded error categories in their files. A review control caught
unverified diagnostic text in an unused page field. Both page exporters now
omit it. Local replay inputs and observations are still restricted data.

The prior page audit could count the same successful response field check
twice in a synthetic report. Replacing another check with that copy now
prevents a strict pilot pass. No evidence suggested that core produced such
a duplicate. Both public templates were exercised with synthetic hosts.
No product rerun or verification of the external nine-step file is claimed.

The object runtime matrix exposed 14 failures before the rule was applied.
After updating the controlled polling fixtures, the object suites passed
610 tests. Both SQLite example commands passed. A separate command-line
check of the missing control on backend and e2e, with each export profile,
returned exit 1, step ERROR, later step BLOCKED and aggregate FAILED. The
declared check remained visible without a fabricated positive result or a
source label in either export.

### Complexity and compatibility

Radon 6.0.1, Python 3.12.13, default `cc_visit`. These are individual function
scores. They do not measure the overall strength of the tests.

| Function | Baseline | Candidate |
| --- | ---: | ---: |
| UI projection run | 144 | 67 |
| Document loader | 114 | 41 |
| UI evidence validator | 110 | 27 |
| Browser network policy initialization | 43 | 2 |
| Browser action execution | 53 | 16 |

The highest new helper scored 38. Comparing the standalone loader with
the baseline over 80 tracked Scenario documents gave identical outcomes.
The same six Flow-dependent documents require a Flow context. A further
2,868 variations of individual step fields produced identical loaded data
or rejection diagnostics. Independent review checked validation order,
browser receipts, cleanup, failure classification and network policy.
These finite comparisons cannot establish equivalence for every input.

## Local acceptance

Independent reviews passed for object observation, the example harnesses
and the mechanical refactor. The historical absence rule and the page
diagnostic finding were resolved and rechecked. Local acceptance passed.
Submission requires separate authorization.

- The guarded full run passed all 7,786 tests collected at launch, including
  1,382 browser tests. It exited 0 with one existing dependency deprecation.
- After the final example fixes and three additional regression tests,
  the guarded run with `--ignore=tests/browser` passed 6,407 tests. Browser
  code and tests were unchanged. Final collection contained 7,789 tests.
- Core-only runs on Python 3.11 and 3.12 each passed 6,310 tests and skipped
  one optional demo module requiring HTTPX. The lock, repository hygiene,
  open-source litmus and whitespace checks passed. Tracked YAML and the
  declaration vocabulary were unchanged.
