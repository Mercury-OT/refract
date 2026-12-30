# Minimal Refract Onboarding

This guide is anchored in the tested, clean-room example under
[`examples/minimal/`](../examples/minimal/). The target is a neutral in-process
REST application: it needs no network, browser, telemetry, or product-specific
service. Its create endpoint returns bare JSON and its delete endpoint returns an
empty 204 response.

## The minimum integration surface

A request/response-only integration needs four adapter-facing pieces:

1. `Authenticator` binds each logical user to a fixed principal and creates a
   fresh `UserSession` when core requests authentication. Core owns session reuse.
2. `ApiDriver` executes the resolved request against the target.
3. `ResponseNormalizer` maps target responses into Refract's success flag and
   field map.
4. `resolve_request` maps a declared logical request to the target's real request.

The callable is `resolve_request(action: ports.RequestAction) -> ports.RequestSpec`.
Its five fields are the bound logical method, path, body, query, and business
headers. It does not receive Scenario, Step, expectations, or the full parameter
map. The outer value is frozen; nested containers are independent copies owned
by the resolver. Preserve declared business values and return the target routing
as RequestSpec. Core compares it with its independently retained declaration.

Adapters using the former three-argument resolver must update their Python
signature; there is no legacy retry. UI adapters likewise remove Scenario/Step
arguments as shown in [browser support](browser-support.md). Scenario YAML,
include pins, and execution states do not change. Authentication and opaque
browser/session handles retain their existing lifecycle. These input controls
do not certify the truth of arbitrary adapter observations; see the
[threat model](threat-model.md).

For an existing integration, the [selected compatibility notes](../CHANGELOG.md)
provide dated commits, old/new signatures and the low-level binding-helper
migration separately from adapter ports.

For a fixed single-file API upload, use the
[standalone upload/read consumers](../examples/file_upload/README.md). The
Scenario names a reviewed local asset and its content fingerprint. An API
driver opts in and sends the frozen bytes; it never reads the Scenario's
expectations or replaces the asset. File-free drivers stay unchanged. The
examples use real local HTTP and read actual saved bytes; an upload success
response by itself cannot establish that a file was stored correctly. This
API slice does not itself establish browser selection or download behavior.

For page selection followed by a separate Submit click, use the
[browser single-file consumers](../examples/browser_file_upload/README.md).
`select_file` supplies the frozen file; the click's `expect.request.files`
checks the actual upload independently. Explicit UI capabilities and native
binary request observation are required. Missing or ambiguous evidence errors;
the helper never refills it from the file declaration. Start with live e2e for
the complete upload/read example; its direct API read remains unsupported by
frontend mocks. See the [bounded browser guide](browser-support.md#single-file-selection-and-submission).

Object-specific UI clicks additionally require an explicit
`supports_object_targeting(mode)` opt-in and a checked actual-selection receipt.
Ordinary clicks need no migration; an old driver cannot ignore a new `object_id`
silently. The [browser mapping guide](browser-support.md#object-specific-clicks)
and [two synthetic consumers](../examples/ui_object_targets/README.md) show how
existing links/form actions supply identities without changing the target product.

The minimal wiring is copied directly from
[`examples/minimal/adapters.py`](../examples/minimal/adapters.py):

```python
def build_adapters(app: MinimalRestApp | None = None) -> runner.Adapters:
    app = app or MinimalRestApp()
    return runner.Adapters(
        auth=MinimalAuthenticator(),
        api=MinimalApiDriver(app),
        state=None,
        ui=None,
        recorder_factory=InMemoryRecorder,
        resolve_request=resolve_request,
        normalizer=MinimalResponseNormalizer(),
    )
```

The recorder is Refract's existing in-memory recorder, not another target port.
The example implements no `StateProbe` and no `UiDriver`.

For an independently read storage observation, wire the separate optional
`ObjectStateProbe` through `Adapters.object_state`. The
[SQLite example](../examples/sqlite_records/README.md) uses only the standard
library and an independent read-only connection. Its Scenario declares a
business object, observed ID, field and expected value; SQL and connection
configuration remain adapter responsibilities. Core receives actual facts and
performs the comparison. This does not change the minimum request/response
integration above or the existing trace-based `StateProbe`.

The [delete example](../examples/sqlite_records/scenarios/create_verify_delete.yaml)
uses `object_absent` for the same observed ID after confirming existence and
deleting it. Before a zero-match read can pass, `object_field_equals` must
have located an object of this type in the same run, projection and probe
source. For a rejected creation, use a known record for the control and
the attempted ID for the absence check. Verify that ID separately. A missing
control, failed query or incomplete read yields ERROR. A surviving object
fails the check. Absence has the
scope of the reviewed storage mapping, not every cache or a permission-filtered
list. No storage queries or connection details enter the Scenario.

For a service that accepts deletion before committing it, the
[asynchronous example](../examples/sqlite_records/scenarios/create_verify_async_delete.yaml)
adds `object_poll: {on_timeout: FAIL}` to the delete step. Send the request once,
then read the same object under the caller's PollConfig budget. Complete ordinary
mismatches can retry; acquisition errors cannot. All conditions must match one
snapshot, and a late match cannot pass. The reader must bound its own calls and
release resources; the synchronous port cannot forcibly cancel a hung adapter.
Without the policy, storage checks still read once.

The declaration uses `schema_version: 1`, a required `users` list, a `parameters` mapping, and ordered
steps. API commands are under `do.request`; response checks are under
`expect.response`. Preparation is another visible step. Later steps can use
`{from_step: create, response_field: id}` without declaring binding aliases.
See [SCENARIO.md](../SCENARIO.md) for the complete contract. Old unversioned and
`version: 2` files and the old `actor` field are rejected, not silently upgraded.
With one participant, ordinary steps may omit `user`; with multiple participants,
every ordinary step names one. Reserved `anonymous` may appear in `users`, so
`users: [creator, anonymous]` supports authenticated and unauthenticated actions
in one flow. `users: []` retains its implicit anonymous behavior. Anonymous
actions never authenticate, inherit another user's credentials, or log that user
out. `session: new` on a named-user leaf replaces only that user's current session,
using the same account, not a fresh role assignment; anonymous renewal is invalid.
See [users and sessions](../SCENARIO.md#users-and-current-sessions).

A one-level include can map each local child participant through `with_users`.
Multi-user children require the complete mapping; single-user children also
retain their existing shorthand. Reusing child bytes does not approve new caller
mappings or change child expectations. See the paired Documents callers for a
[named peer](../examples/documents/scenarios/mapped_peer_access.yaml) and
[anonymous participant](../examples/documents/scenarios/mapped_anonymous_access.yaml).
Their common child explicitly allows 401 or 403; each parent separately checks
its exact refusal. A fixed 403 expectation is never broadened automatically.

Ordinary assertion failures are retained while later steps continue by default.
Put `on_failure: stop` on a leaf step when that failure should stop the remainder.
A step needing an unavailable response value is BLOCKED before its action;
independent later steps may run. Execution errors and explicit skips still stop
the projection. A later successful deletion does not make an earlier failed
check pass, and this is not guaranteed cleanup. The strict gate below remains
unchanged. See [continuation and stopping](../SCENARIO.md#continuing-and-stopping).

The example resolver translates the declaration's `records` path to the target's
`/items` route. Keep this boundary explicit in a real integration: declarations
describe logical requests, while `resolve_request` owns target routing and
mechanical transport mapping. Per-request filtering and pagination belong in an
explicit `query` mapping under `do.request`; resolvers preserve those values
without synthesizing business defaults from global parameters. `RequestSpec.query`
holds decoded wire strings, and the driver encodes them at the transport boundary.
The optional UI `expect.request.query` checks the query actually emitted by the
browser. Omission leaves that check out, while an empty mapping requires no query.
See [query rules](../SCENARIO.md#request-query-parameters) and the complete
[filter and next-page example](../examples/documents/scenarios/filter_and_next_page.yaml).
That example follows an observed cursor in a separate declared request; it needs
a fresh isolated Documents target, not hidden adapter preparation.

Business request headers belong in an optional `headers` mapping, not implicit
resolver inputs. Drivers preserve those values and reject collisions with
session-owned credentials. UI header requirements check actual browser traffic
without supplying the expected values to the page. Response `header_equals` and
`header_absent` use complete raw header observations, not normalized fields or
an empty dictionary standing in for unavailable evidence. Names are
case-insensitive; values are exact strings. See the
[header contract](../SCENARIO.md#business-request-headers) and the complete
[idempotent retry/read declaration](../examples/minimal/idempotent_create.yaml).
The latter is a separate header-capable example; the introductory minimal
driver below is not silently upgraded into a complete header recorder.

`ResponseNormalizer` owns response-shape differences. A target may return a
product envelope, bare JSON, or an empty 204 response; the adapter must convert
all of those into a truthful `NormalizedResponse`. In this example, bare JSON
becomes the normalized field map, while 204 becomes `succeeded=True` with
`fields={}`.

Use `status_equals` for a required HTTP outcome and check the business
fields that distinguish it. For example, a 200 response can still carry
a rejection code. `success` and `failure` use the adapter's normalized
classification. Test that mapping with independently specified samples.
Use `status_in` only when the contract allows every listed response.

When a rule requires an exact result, choose controlled inputs with a
reviewed expected value. If a test only compares two dynamic observations,
record which part of the rule remains unchecked. Two outputs can agree
and both be wrong.

Use response `field_equals` to compare an entire normalized object or list with
a parameter or earlier response. `field_not_equals` requires a present, valid
value that differs; absence is not evidence of inequality. Object keys must match
completely and list order matters. Keep success/status and object-identity checks
so two error payloads or two different resources cannot prove an unchanged
business record. See the [comparison rules](../SCENARIO.md#complete-response-field-comparison)
and the complete [read/refusal/read example](../examples/minimal/rejected_update_preserves_content.yaml).
Its tests use an independently implemented synthetic target; it does not claim
that the introductory minimal driver supplies every example capability.

When an observed normalized field is already a dictionary, a response reference
may add `key: id` to read one literal key. For a list, use `matching` plus
`member_field` to read a field from exactly one matching member. Keep selection
in the declaration rather than teaching the normalizer each Scenario's desired
record. Missing, ambiguous or unusable values block the consumer before action;
the resolver must not invent an ID. See the [member reference rules](../SCENARIO.md#dictionary-keys-and-unique-collection-members),
the [create/list/update/read declaration](../examples/minimal/create_locate_update_read.yaml)
and the [dictionary declaration](../examples/minimal/dictionary_record_reference.yaml).
These separate synthetic examples require suitable targets and do not enlarge
the introductory minimal driver's capabilities. Stable existing flat field
aliases remain usable, and no automatic pagination or global uniqueness is proved.

For repeatable creation on a target retaining old data, declare a run-scoped
`{from_run: unique}` parameter and use `concat` to compose string values. The
runner freezes one value per source parameter, include instance and execution
projection; repeated references reuse it and contract follows backend. Explicit
parent inputs remain shared when passed to children. It is not an object ID or
a cleanup mechanism. The [create/locate/read example](../examples/minimal/run_unique_create_locate_read.yaml)
still selects exactly one member of the actual response before reading its ID.
See the [run-value and composition rules](../SCENARIO.md#run-values-and-string-composition)
for reuse, type failures, included parameters and low-level projection callers.
Parameter dictionaries containing reference-like keys must use the explicit
whole-value `literal` wrapper; do not rely on a reference-shaped object being
silently treated as data.

Use `field_compare` for a numeric response bound and `collection_length` for an
actual list-length bound. A count reported by the service is not a substitute for
checking its returned list. Keep content checks as well: a wrong page can have
the correct size. The [pagination example](../examples/documents/scenarios/check_page_limits.yaml)
creates its own documents, checks both bounds, and follows the actual cursor.
See the [type and failure rules](../SCENARIO.md#numeric-fields-and-list-lengths);
missing or invalid evidence is never coerced to zero. The separate synthetic
examples do not extend the introductory minimal driver's supported operations.

Time-sensitive inputs can use direct parameters such as
`{from_run: time, offset: {days: 7}}` or `{from_run: time, offset: {hours: -24}}`.
They share one UTC base per selected run. Pass an exact UTC millisecond string
as the Python runner's `run_time` keyword to reproduce those inputs; this does
not change the target's clock or reproduce its data. The report retains the base
and derived time metadata. See the [time contract](../SCENARIO.md#run-relative-utc-time)
and [expiration example](../examples/minimal/create_expiring_record.yaml).
Like the other extended examples, it uses its own synthetic test consumer rather
than extending the introductory minimal driver's operation set.

## Projection capabilities

Run `contract` together with `backend`. Contract consumes the recordings made by
the backend projection and is rejected if requested on its own. The tested
[`create_and_delete.yaml`](../examples/minimal/scenarios/create_and_delete.yaml)
scenario uses only declared requests and response assertions, then runs with
`("backend", "contract")`.
Contract checks response compatibility over the verified backend recordings.
It neither sends the query again nor independently observes the query on the wire.

`StateProbe` is optional until a scenario declares `backend_state` assertions.
Without it, those assertions are skipped as an explicit degradation. The report
keeps `status == "DEGRADED"`, and `rep.degradations()` exposes the projection,
step id, and reason. The
[`state_degraded.yaml`](../examples/minimal/scenarios/state_degraded.yaml) scenario
is the CI anchor for this behavior.

UI primitives need a stepwise UI adapter. Unsupported projection/action
combinations are rejected before target side effects. Frontend does not execute
direct API steps. E2e may execute explicitly declared API steps without a
browser; it must never send an extra request to repair missing or incorrect UI
traffic. Selecting backend does not verify UI interactions.

## Strict quality gates

Use `rep.status == "PASSED"` as an explicit strict gate. `rep.passed` is now
equivalent for DomainResult, RunReport and FlowReport: DEGRADED returns false.
Older callers that intentionally permitted degradation must make that choice
explicit; see the [Python migration notes](../CHANGELOG.md). An empty
`rep.degradations()` is a useful supplementary observation, but it must not be
used as a gate on its own: `EMPTY` and `NOT_SELECTED` reports also have no
degradations. This runnable check is copied directly from
[`examples/minimal/run_example.py`](../examples/minimal/run_example.py):

```python
def run():
    adapters = build_adapters()
    rep = runner.run_scenario(
        SCENARIO_PATH,
        adapters,
        projections=("backend", "contract"),
    )
    # Explicit strict gate; rep.passed has the same meaning.
    assert rep.status == "PASSED"
    assert rep.degradations() == []
    return rep
```

In that example, the status assertion is the gate. The degradation assertion is
an additional confirmation that no skipped capability is hidden in the report.

## Honest boundary

A request/response-only integration provides request execution, response
assertions, and contract comparison. It does **not** provide internal-state verification
and must not be presented as equivalent to full verification. Add a `StateProbe` when
internal-state evidence is required. Add a `UiDriver` only when frontend or end-to-end
behavior is in scope.

## CI anchors

Every capability claim above is exercised by
[`tests/test_minimal_onboarding.py`](../tests/test_minimal_onboarding.py):

| Claim | Tested source |
| --- | --- |
| Three ports plus `resolve_request` run backend and contract successfully | `run_example.py` and `create_and_delete.yaml` |
| Missing state capability is visible as a degradation | `state_degraded.yaml` |
| Missing UI capability is rejected before side effects | `adapters.py` with `ui=None` |
| Empty 204 responses normalize to success with no fields | `app.py`, `adapters.py`, and `create_and_delete.yaml` |
| Guide code cannot drift away from the example | every fenced block is checked against `examples/minimal/` |
