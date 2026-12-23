# Local Studio — inspect, run and review

## Decision and scope

This first integration covers three increments in order, with one maintainer
review of the integrated result. The interaction reference is Studio 02.6
(SHA-256 `2cb8c979dc7bcc1ddbc7772722c673109f1f0dfbfb17ecc5538c80d5d707e6df`).
Keep its four regions, light/dark appearance, projection order, compact nodes,
independent expansion, path of a selection and in-place history. Build new
code from the design. No prototype code, fixtures, translations of verdicts
or simulated outcomes in the implementation. Use the public assets, examples
and English interface. Final visual acceptance belongs to the maintainer.

The viewer is read-only. A separate explicit local operator command enables
execution. No edits, file generation for declarations, single-run shortcuts for
Flow-dependent nodes, branches, new YAML, core changes, real product access,
or new report semantics. Only existing version 1 exports and ordered Flows
are in scope. No service is required to use core.

## 1. Read

- A checkout-local service opens the operator's project root. A bundled example
  workspace also offers public examples with explicitly registered targets.
  Use only relative known entries. Find Scenarios and Flows, keep invalid or
  dependent entries visible and reject execution. Do not select an adapter
  or read arbitrary files on instructions from a declaration or web client.
- Validate through core without invoking an adapter. Show the symbolic snapshot,
  ordered invocations including repeated ones, logical users, parameters,
  source references, steps and declared checks. Preserve missing metadata.
  Avoid guessing Grid, descriptions and runtime values. Use core's inventory
  for projection scopes. Distinguish an unexecuted declaration from a report.
- Preserve horizontal layout, panel resizing, step and issue expansion, fit,
  pan, zoom and selection. Use text-safe output. No remote assets or telemetry.

## 2. Run

- An explicit run uses one selected supported projection, in E2E, Frontend,
  Backend, Contract display order. Contract requires Backend in the same
  invocation. Expose and confirm this consequence before executing. Viewing
  an existing report or switching scope never triggers an action.
- The operator selects a trusted zero-argument factory outside YAML. Authorize
  only known target and projection combinations. Detect any change to reviewed
  declarations and dependencies before side effects. One execution at a time,
  bounded waiting, no unattended retry. Show pending and final states only.
  Keep service errors separate from core decisions. Never surface raw exceptions.
- Use local loopback only, exact host and same-origin requests, a session
  capability for privileged requests, strict content types and no CORS or
  caching. Only static Studio resources and the approved API are served.
  The operator controls the checkout, import path, destination and local
  machine. A malicious local host or compromised browser is outside this model.

## 3. Review

- Retain each core document with Studio's own run ID, target, projection, time
  and elapsed time in an owner-only local store. Keep the default and
  full-local profiles separate. A full-local run and opening a saved local
  report require explicit per-use consent. Keep its warning visible throughout.
  Never derive new data from adapters, raw YAML, traces, cookies or log text.
- History stays on the canvas, uses that run's snapshot and offers a clear
  return to live declarations. No silent pairing with newer declarations.
  Preserve native statuses at each level. Link observations by invocation,
  projection, qualified step, point, check and declaration index. Preserve
  repeated attempts, grouped checks, omitted observations and blockers.
  A group verdict cannot stand in for an individual check. Never infer success
  from absence, counts, a digest or a process exit. Display only available
  expected and actual data. Distinguish missing, withheld, null, zero and false.
- Keep failure rows in nodes. Support independent and bulk expansion, with
  details in the inspector. No inferred explanation or secondary verdict.

## Evidence required

Verify offline discovery and no imports of unselected hosts, changed files,
malformed inputs, blocked and failed states, unknown report versions, local
profile isolation and disclosure, persistence over restart, and refusal of
out-of-scope requests. Exercise real Scenario and ordered Flow runs using
isolated sample systems, including a browser where available. Check history,
projection selection, repeated check names, navigation and unsaved selection
with a real browser. Review implementation independently against these
criteria, run applicable suites and record any limits before handoff.
Submission is a separate decision.

## Local verification

[Operating instructions and limitations](../../studio/README.md) accompany
the local component. The browser reads declarations, runs one authorized
selection at a time and reopens saved snapshots. It does not author YAML or
manage the test environment.

- Used an isolated document target for success and wrong-title paths. Core
  failed the intended title check and blocked the next two steps. The
  default report withheld the observed value. The approved local field was
  visible only after opt-in. On replay, changing the same file on disk did
  not replace the saved declaration.
- Ran the records lifecycle through live Chromium and the archive menu
  through mock and live Chromium. Verified the menu and the eight-step
  lifecycle from the browser client. The Contract example ran Backend once
  and retained the group verdict separately.
- Independent service and viewer reviews identified mixed-profile records,
  worker exit-code ambiguity, numeric precision, incomplete parameter and
  blocker display, canvas fitting and ambiguous result scopes. Regression
  tests cover the corrections. Both reviewers rechecked the fixes. One
  negative control pairs a passing Contract domain with a degraded Scenario.
- Reproduced blocked navigation to a grouped source, preserved both header
  attempts at one poll check and distinguished integer and floating-point
  mismatches on both current and saved runs. Kept the original ordinal
  positions of repeated field checks.
- The public examples exercise public synthetic systems only. This covers
  one operator, one trusted checkout and a modern browser. Visual approval
  and authorization to submit remain with the maintainer.
### Verification results

The existing full suite started before Studio tests were added. It passed
7,679 tests on Python 3.12 with one existing dependency deprecation warning.
All 52 Studio tests passed in a separate run, including 11 browser interaction
tests. Final collection found 7,731 tests. Run both groups from the repository
root with the dev and demo extras and Chromium installed.

```bash
python scripts/run_tests.py --output-dir "$TMPDIR/studio-regression" -- -q
```

Use a fresh output directory. With only the dev extra, Python 3.11 and 3.12
each passed 6,252 tests with one optional demo skip. The three isolated core
checks passed with the package installed. The dependency lock check,
repository hygiene and local whitespace checks passed. These are local
checks only.
