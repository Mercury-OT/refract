# D1. Keep external exception text out of execution reports

**Approved specification, 2026-12-11.** Baseline `cac0d31`.
The maintainer authorized implementation of this scope. Independent audit and architect acceptance precede
separate submission authorization.

## Defect and scope

In a synthetic authenticated GET with no business headers or files, a driver
raised `ConnectionError` containing a credential marker known only to the
session and driver. Both backend and explicit API execution in e2e returned
step ERROR and aggregate FAILED. The marker reached `StepResult.detail` and
an existing example serializer. The report's default representation omitted
it. Checking only printed output would miss the defect.

An exception crossing from an integration into core must never supply free
text to an execution report. Keep enough information to locate the operation
and recognize the failure category. The same rule applies to ordinary and
polling requests, mock and live UI, contract replay, one-level includes and
Flow. Preserve the existing check and status model, continuation, evidence
ownership, actual call counts and resource cleanup.

Sources are public code, existing tests and synthetic fault injection. The
[cooperative adapter boundary](../threat-model.md) applies. This repair covers
exception-derived diagnostics. Arbitrary normal return data, diagnostic notes,
assertion differences and raw recordings can still be sensitive. It makes no
claim that a report is safe to publish, that a malicious in-process adapter is
contained or that an integration's own logging is controlled.

## Two increments, one acceptance decision

### A. Protect calls at their origin

1. Guard external method lookup and invocation, including capability checks
   and supplied callbacks. Obtain a method inside the guard so a raising
   property cannot bypass it. Apply the rule even with empty headers, no
   files, an anonymous user or previously successful calls. Cover initial,
   retry, final, re-read and cleanup paths.
2. Before an external exception reaches core control flow, reduce it to a
   fixed operation and a category from the built-in allowlist moved from backend to
   [errors.py](../../refracto/errors.py). Unknown subclasses
   use an approved base or `Exception`. Preserve exact validated action
   reasons and the cleanup flag through [errors.py](../../refracto/errors.py).
   Keep existing fixed, value-free failure messages where already protected.
   Do not run an external exception's string or representation methods,
   forward its class name, inspect its message, or store its arguments,
   notes, exception chain, traceback or object in a report.
3. An adapter raising a `ValueError`, a dependency exception or a timeout
   class used by core still reports an external failure. It cannot select
   BLOCKED, a tolerated poll timeout, a retry or a different operation.
   Preserve genuine core binding and polling decisions.
4. A raising recorder factory currently prevents the runner from returning
   a report. Preserve that invocation failure with a fixed, sanitized error
   and no displayed original exception chain. Do not invent a failed step,
   repeat already executed work or return a partial success. Document the
   change to caller-visible factory diagnostics. The same invocation rule
   applies if bundle lookup or copying evidence for Flow replay fails outside
   a step.

### B. Protect every conversion to a report

Classify by **where the diagnostic was constructed**. Core and adapters can
both raise ordinary `ValueError`. A type, message prefix, traceback location
or a matching piece of text cannot establish that the message is safe.

- At reviewed core failure sites, construct a closed internal diagnostic
  code with a fixed rendering. Any variable parts must come from validated
  core context, such as an owned step identity, the operation, a finite
  reason or the cleanup flag. Use an internal carrier or equivalent explicit
  result. Never wrap arbitrary text as a trusted diagnostic. Reclassify
  exceptions at an external boundary even if they resemble that carrier.
- At report construction, render only validated diagnostic data. Map any
  other exception to a fixed phase and safe category without formatting the
  exception. This includes failures in copying, equality, property access
  and validation of returned evidence. If classification itself fails, use
  a constant generic execution error. Retain specific reviewed explanations
  for legitimate core errors, including missing dependencies and trace
  mismatches. Preserve valid blocker identities from core binding only.
- Audit indirect conversions into check details as well as direct step
  errors. A string already built from an external exception cannot become
  safe by passing through another error. For each conversion, record the
  protected source or a control proving external text cannot reach it.
- Keep the primary safe failure when cleanup also fails. Preserve separate
  Flow cleanup ownership and safe copied results in contract. Ordinary
  assertion mismatches keep their existing meaning. Catch ordinary
  exceptions only. Do not intercept process-control exceptions.

Run focused controls after each increment. Both increments must pass together
before the defect can be closed. No raw-error mode, logging sink or exception
archive is added. For deeper diagnosis, the integration owner can inspect
the failing callback with a local debugger.

## Review map at the baseline

| Surface | Required coverage |
| --- | --- |
| API and normalization | `headers.py:107`, `projection/backend.py:274,310,400,492`, `projection/ui_stepwise.py:510,781`, `normalization.py:32–54`, `contract/store.py:172`. Cover session credentials independently of conditional header and file handling. |
| State and timing | `projection/backend.py:208,218,609`, `projection/ui_stepwise.py:497,539,546,732` and `asyncwait.py:34–47`. Include the last observation after timeout and injected clock and sleep failures. Preserve protected object reads and waits in `object_state.py:81–94,122–165`. |
| Recording | `projection/ui_stepwise.py:453–489,721,784`. Test write, first read and subsequent reads separately, including a file without headers. Retain `projection/recording.py:45–83` protections and pairing checks. Cover factory calls in `runner.py:106,120,189`. |
| Driver lifecycle | `projection/ui_stepwise.py:578–619,657,669,733,741`. Include mode support, wait snapshots, open, action, replacement and close. Retest authentication, resolver and upload capability guards in `projection/sessions.py`, `projection/backend.py` and `files.py`. |
| Result construction | `projection/backend.py:551–552,577–578,636–654`, `projection/ui_stepwise.py:551–557,636–637,809–840`, `projection/contract.py:126–163`. Separate contract preflight from provider replay. Inspect synthetic recorder, Flow publication and cleanup steps, and contract copies in `runner.py:197–215`. |
| Indirect conversions | Review `declaration/binding.py:258–259,293–300,325–330`, `declaration/collections.py:31–32` and `declaration/field_comparison.py:51–52` for reachability. These are audit targets, not established leaks. |

Paths in the table are relative to `refracto/`. Limit implementation to
affected execution paths, shared diagnostic handling, regression tests and
corresponding public documentation. Keep the existing action failure contract,
port signatures, YAML, schema version 1, vocabulary, report fields and
`passed` unchanged. No new adapters, browser capabilities, serializer, CLI,
dependencies or CI changes. Keep public core independent of adapters.

## Acceptance and independent audit

| Control | Required result |
| --- | --- |
| Baseline and repaired runs | Demonstrate the opening reproduction before the fix. After repair the same requests retain ERROR, FAILED and false `passed`, with a safe category such as `API request failed (ConnectionError)`. Use only synthetic markers. |
| Per-path injection | Exercise each external operation in the review map on applicable projections, including an include and a multi-node Flow. Cover ordinary, header-bearing and file-bearing cases, successful earlier calls and later failures. Preserve original stop, continuation, session, recording and cleanup behavior. |
| Trusted versus external | Raise the same built-in error type at an external callback and a reviewed core validation site. Only the latter retains the specific core explanation. Test a fake internal exception, a custom class name, hostile string methods, chained errors, a raising getter and failing copy or comparison. No extra calls, forged blockers or callback-induced timeout skips. |
| Dual failures | Combine snapshot and close failures. Check the safe primary and cleanup diagnoses in an ordinary run and the distinct Flow cleanup result. Check factory failure before a report exists. |
| Disclosure checks | Inspect actual step and check details, skips, diagnostics, blockers, nested and copied results, localization, degradations, default representations and an existing serializer in memory. Use a marker present only in the fault or credential, absent from legitimate evidence. Test that forbidden string methods were never called. |
| Behavior controls | Valid responses still pass, real mismatches fail, missing probes degrade, genuine dependency failures block and real poll deadlines follow their policy. Preserve existing safe browser reasons, invalid-reason fallback, verified evidence and cleanup counts. |

For audit, record changed files, reproduction commands, exit codes, remaining
exception-to-text sites and their rationale. Independently challenge both
increments using the actual runners. Require focused tests, the complete
suite including real Chromium, both supported core-only Python runs, the
open-source litmus, documentation controls, lock, hygiene and diff checks.
Include a manual public-source and information review.

Measure the five functions below with Radon 6.0.1 `cc_visit` defaults on
Python 3.12, counting nested functions separately as at `cac0d31`. Compare
the same qualified functions in source at the baseline and candidate. Record
both scores. No increased score is authorized. If an increase appears
unavoidable, stop and return to the maintainer before proceeding.

| Function | Maximum |
| --- | ---: |
| `refracto.projection.ui_stepwise.run` | 154 |
| `refracto.declaration.loader._load_document` | 114 |
| `refracto.projection.ui_stepwise._validate_evidence` | 110 |
| `refracto_browser._policy.BrowserNetworkPolicy.__post_init__` | 43 |
| `refracto_browser._support.BrowserSupport.perform` | 53 |

## Local verification record, 2026-12-11

The original synthetic credential failure is covered by
`test_session_data_in_driver_error_never_reaches_serialized_step`. Before the
repair, 41 of the first 56 API controls, all 22 initial UI controls and 7 of
8 initial binding controls failed. These counts refer to separate development
runs. Additional negative controls were added during review.

### Changed surfaces

- `refracto/errors.py` and `_diagnostics.py` check a closed set of renderings
  at construction and use. The operation guard also covers method lookup.
  `headers.py`, `files.py`, `query.py`, `normalization.py`, `state_evidence.py`,
  `asyncwait.py` and `object_state.py` protect data and timing boundaries.
- `refracto/projection/` changes cover backend, ui_stepwise, sessions,
  recording and contract. `contract/store.py` protects replay. `runner.py`
  protects factory, lazy port lookup and Flow evidence copying outside steps.
  Invocation failures produce a sanitized exception and no partial report.
- `refracto/declaration/` changes cover binding, collections, field_comparison,
  http_status, numeric_comparison, object_state and run_values. Only evidence
  from the current lookup can identify a blocker. The remaining string
  conversion of a resolution error in binding is a core value-resolution
  string, including the fixed concat operand notice. Collection and contract
  difference messages likewise use domain errors returned as data. YAML
  validation diagnostics are outside execution. No callback exception is
  interpolated there.
- Tests add four exception diagnostics modules and response copy ownership
  checks. Existing header, HTTP status and rejection tests now expect
  protected diagnostics. Public documentation changes cover this record,
  the roadmap, threat model and compatibility notes.

Independent review reproduced four disclosure paths involving a diagnostic
lookalike, a nested dependency, an adapter property and late Flow copying.
A copy hook could also change both request records. The repair revalidates
both against the independent outbound request. All five findings were
rechecked. The auditor reported 1,037 focused passes and 20 additional
request-integrity controls with the expected errors and no retained
recordings. Only public sources and synthetic evidence were used.

### Commands and results

Use a fresh temporary output directory per run. Core runs use the repository
as the import root and isolated interpreters with the test dependencies only.

- `python -m pytest -o addopts='' -q tests/test_*exception_diagnostics.py tests/test_response_copy_ownership.py tests/test_opensource_litmus.py`
  passed 181 tests, exit 0.
- `python scripts/run_tests.py --output-dir "$OUT" --suite-timeout 600 -- -o addopts='' -q --tb=short`
  passed 6,031 tests on each of Python 3.11 and 3.12 with the optional
  demo dependency skip on each, both exit 0.
- `python scripts/run_tests.py --output-dir "$OUT" -- --ignore=tests/browser -o addopts= -q -r fEs --tb=short`
  passed 6,128 tests after the audit fixes with one dependency deprecation
  warning, exit 0. This includes the real browser demo.
- Radon 6.0.1 on Python 3.12.13, `cc_visit` on baseline and candidate
  source in table order, measured 154 to 144, 114 to 114, 110 to 110,
  43 to 43 and 53 to 53. Exit 0.
- `uv lock --check`, `bash scripts/check_repository_hygiene.sh`,
  `git diff --check` and `git diff --cached --check` exited 0. Untracked
  task files also received a separate content and whitespace review.
- `python scripts/run_tests.py --output-dir "$OUT" -- -q -r fEs --tb=short`
  completed all 7,417 cases including Chromium, exit 0 and one dependency
  warning. Collection preceded the last independent review corrections.
  The two core suites, targeted regressions and the run excluding
  `tests/browser` above include those corrections. The cumulative full
  suite will also exercise the final candidate.

**Architect acceptance.** The bounded repair passes local review. No claim
of general export safety follows. No submission has been authorized.
