# D2. Declared checks and links to reported observations

**Implementation scope authorized on 2026-12-11.** Follows the execution
diagnostics repair. This additive metadata is provisional. Any publication
requires separate authorization after independent audit and local acceptance.

## Problem and limits

A step can fail before recording a check. A blocked step may never run.
An empty list of observations cannot tell a reader which obligations were
declared. Repeated checks with the same name or endpoint are distinct.

Record the projected declaration independently of execution. Keep every
existing status, check, order, skip, scope note, blocker, localization rule,
comparison, polling deadline, action, port and pass rule unchanged. No YAML,
new check, three-valued result, new judgment, change to the declaration
model or data supplied to adapters. An unlinked declaration is not evidence
of either success or failure. A link describes retained results only.

## Data contract

- Add frozen `DeclaredCheck(step_id, point, index, check)`. Use the expanded
  step ID including Flow and include qualification, the existing core point
  name, a zero-based index **within that point** in declaration order and a
  check name. All four are value-free. Never include assertion parameters,
  logical fields, headers, user values, expected data or observed data.
- Add `StepResult.declared_checks` and `CheckResult.declarations` as tuples
  with empty defaults. Add optional zero-based `CheckResult.attempt_index`
  for retained HTTP poll results. All additions are keyword-only and excluded
  from equality and default representation. Keep existing positional
  constructors, display, status and Python boolean behavior.
- Core derives inventories for returned steps independently of adapters.
  Include declarations on ERROR, BLOCKED, SKIPPED, FAILED, PASSED and steps
  with no evaluated check, including preflight failure. A step without an
  in-scope obligation has an empty inventory. Keep existing exclusions in
  `not_checked`. Do not invent a result for an unselected domain or a
  missing observation. A declaration may have zero, one or many links.
- Record existing checks in point order frontend, request, response,
  backend_state. Preserve indices from the original arrays even if probes
  are missing or assertions execute in groups. Associate at the evaluation
  site or by an exact complete ordered group. Never pair by name alone,
  details, values or the order of returned objects.

## Projection rules

| Projection | Inventory and result links |
| --- | --- |
| backend | Response and backend state, including state rejected at preflight for lack of a request. Exclude UI behavior. Count the existing transport check for an asserted UI request. Include the existing single business-header check wherever sent through the API path. |
| frontend | UI checks plus the asserted request and response of a UI action, without backend state. Direct API steps are unsupported here. Keep their existing preflight failure and no projected checks. |
| e2e | UI, asserted request, response and backend state as applicable. Direct API steps use the backend rules for checks. |
| contract | Only declared response constraints on request-bearing steps. Transport shape, UI and state do not receive separate assertion results. Preserve empty contract behavior. |

A single `expect.request` is `request/request` at index 0. The existing
`request/headers` result for API sends uses the next request slot, or 0 if
there is no asserted request. For browser actions header comparison is part
of request verification. Do not invent a separate header result for it.

- Every retained request-header result during HTTP polling links to the same
  declaration with its actual attempt index. Link retained response checks
  to the terminal or last observed HTTP attempt, including timeout FAIL.
  Timeout SKIP retains only the existing request history. Link subsequent
  state checks to the winning HTTP attempt when applicable. Span and object
  re-observation do not create new HTTP attempts or synthetic checks.
- Keep the original indices through grouped object reads even for interleaved
  repeated checks on different objects and mixed span checks. Keep distinct
  included invocations and Flow nodes separate. A probe skip leaves that
  declaration visible without a check.
- Contract retains its existing grouped diff. A clean diff links to all
  evaluated endpoint response constraints. A failing diff links to the
  affected endpoint group only. **No per-member verdict can be inferred.**
  Summary inventory covers all evaluated groups, including those without
  a separate result. Global contract error lists all candidates. Individual
  execution errors and skipped provider execution list only their own
  projected declarations. Exclude unevaluated endpoints from aggregate
  links. Never forward backend links to a contract result.
- Flow publication, recorder and cleanup failures are synthetic with no
  declarations. Do not identify them by a reserved-looking name alone.
  Cover scope rebuilding at Flow preflight, node stops and replay fallback.

## Acceptance

Use neutral synthetic declarations through direct projections, both public
runners and one-level includes. Assert exact inventories and links for
duplicate names, mixed spans and grouped objects, UI request/header scopes,
missing data, probes, degraded paths, early errors, blocked steps, a Flow
preflight failure and later stopped node, real and synthetic name overlap,
contract success, partial comparison failure, blocked endpoints and global
failure. Test at least two polling attempts, success, FAIL and SKIP. Look for
marker values in the new data recursively. Compare pre-existing reports
without the new metadata, guard defaults, compare and repr, and retain the
strict pass gate. No callback or observation may be repeated for reporting.

Run both Python core-only suites, representative real browser and demo
checks, the open-source litmus, hygiene, lock and diff checks. Recheck the
five [complexity ceilings](execution-exception-diagnostics.md) with the same
method. Require independent challenge of the grouping and exclusion rules,
and a public-source review. Run the cumulative suite including Chromium
before the next delivery boundary.

## Local acceptance, 2026-12-11

Core now attaches value-free positions to projected steps and retained
observations. Contract groups do not grant individual passes. The reviewer
found that a state declaration without a request was absent after preflight
failure. Four failing examples now retain their declarations on ERROR and
BLOCKED. Independent recheck passed 1,229 targeted cases and 192 synthetic
object/span probe combinations. No YAML, status or approval change.

- `python -m pytest tests/test_check_inventory.py tests/test_inventory*.py -o addopts= -q`
  passed 62 cases.
- `python scripts/run_tests.py --output-dir "$OUT" --suite-timeout 600 -- -o addopts='' -q --tb=short`
  passed 6,093 on each isolated Python 3.11 and 3.12 with the optional
  dependency skip. Each run includes the open-source litmus.
- `python scripts/run_tests.py --output-dir "$OUT" -- tests/browser/test_flow_contexts.py tests/browser/test_browser_flow_consumer.py tests/demo/test_demo_include.py tests/demo/test_demo_stepwise_e2e.py -o addopts= -q`
  passed 23 real browser and demo checks.
- All commands exited 0. Lock, hygiene and diff checks passed. The five
  measured complexities remain 144, 114, 110, 43 and 53 in D1 table order.
  Review covered only public code and synthetic examples.

Architect acceptance covers these additive links. Submission is separate.
