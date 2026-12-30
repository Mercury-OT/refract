"""Backend projection.

Authenticate, resolve and send declared request steps, evaluate responses,
trace assertions through StateProbe, and one-shot object facts through the
separate ObjectStateProbe. Missing evidence capabilities degrade visibly.
"""
import dataclasses
import copy
import secrets
import time
from refracto import asyncwait, ports, object_state as object_observation
from refracto import headers as header_ops
from refracto import files as file_ops
from refracto.inventory import attach
from refracto.query import wire_query, require_wire_query, request_path
from refracto.normalization import normalize_response
from refracto.errors import call_external, call_method, diagnostic, CoreError, CoreTypeError
from refracto.errors import call_external as _call_action_port
from refracto.state_evidence import require_trace_id, validate_state_facts
from refracto.declaration import binding, object_state as object_state_declaration
from refracto.declaration.run_values import ensure_bound_run_values
from refracto.declaration import values
from refracto.declaration import collections
from refracto.declaration import http_status
from refracto.declaration import field_comparison
from refracto.declaration import numeric_comparison
from refracto.report import ScalarDifference, CheckResult, DomainResult, StepResult, ResponseOrigin, PASSED, FAILED, SKIPPED, BLOCKED, ERROR
from refracto.projection.continuation import FlowState
from refracto.projection.sessions import SessionManager
from refracto.projection.recording import ProtectedRecorder, _evidence_equal, _same_recording

_NO_SESSION = object()

def gen_traceparent() -> str:
    return f"00-{secrets.token_hex(16)}-{secrets.token_hex(8)}-01"


def _eval_response(assertion, norm, bound_values=None, inputs=None, *, observed_status=None,
                   observed_headers=None):
    if assertion.check in numeric_comparison.CHECKS:
        params = assertion.params
        expected = numeric_comparison.resolve_expected(
            assertion.check, params["value"], bound_values=bound_values, inputs=inputs)
        ok, detail = numeric_comparison.evaluate(
            assertion.check, norm.fields, params["field"], params["op"], expected)
        return CheckResult("response", assertion.check, ok, detail)
    if assertion.check in header_ops.CHECKS:
        expected = None
        if assertion.check == "header_equals":
            expected, error = values.resolve(assertion.params["value"], bound_values=bound_values, inputs=inputs)
            if error is not None:
                raise CoreError.fixed("response header reference is unavailable")
        ok, detail = header_ops.evaluate(assertion.check, assertion.params["header"], expected, observed_headers)
        return CheckResult("response", assertion.check, ok, detail)
    if assertion.check in http_status.CHECKS:
        observed = http_status.require_observed(observed_status)
        expected = http_status.allowed(assertion)
        ok = observed in expected
        return CheckResult("response", assertion.check, ok,
                           "" if ok else http_status.mismatch(expected, observed))
    if assertion.check == "collection_matching_count":
        params = assertion.params
        ok, detail = collections.evaluate(
            norm.fields, params["field"], params["matching"], params["count"],
            bound_values=bound_values, inputs=inputs)
        return CheckResult("response", assertion.check, ok, detail)
    if assertion.check == "success":
        ok = norm.succeeded
        return CheckResult("response", "success", ok, "" if ok else f"not succeeded (status {norm.status})")
    if assertion.check == "failure":
        ok = not norm.succeeded
        return CheckResult(
            "response",
            "failure",
            ok,
            "" if ok else f"expected failure but succeeded (status {norm.status})",
        )
    if assertion.check == "has":
        field = assertion.params["field"]
        present = field in norm.fields
        return CheckResult("response", "has", present, "" if present else f"missing field {field!r}")
    if assertion.check == "field_absent":
        field = assertion.params["field"]
        absent = field not in norm.fields
        return CheckResult(
            "response",
            "field_absent",
            absent,
            "" if absent else f"unexpected field {field!r} present",
        )
    if assertion.check in field_comparison.CHECKS:
        field = assertion.params["field"]
        expected, ref_error = field_comparison.resolve_expected(
            assertion.params["value"], bound_values=bound_values, inputs=inputs)
        if ref_error is not None:
            return CheckResult("response", assertion.check, False, ref_error)
        ok, detail, difference = field_comparison.compare(assertion.check, norm.fields, field, expected)
        return CheckResult("response", assertion.check, ok, detail,
                           scalar_difference=ScalarDifference(field, *difference) if difference else None)
    return CheckResult("response", assertion.check, False, "unknown response check")


def _eval_span(assertion, facts, bound_values=None, inputs=None):
    # Consider every matching span with the requested name. A repeated operation,
    # parent/child pair, or retry must not collapse into one observation.
    name = assertion.params["span"]
    matching = [s for s in facts.spans if s.name == name]
    if assertion.check == "span_exists":
        ok = bool(matching)
        return CheckResult("backend_state", "span_exists", ok,
                           "" if ok else f"no span {name!r}")
    if assertion.check == "span_attr":
        if not matching:
            return CheckResult("backend_state", "span_attr", False, f"no span {name!r}")
        attr, op = assertion.params["attr"], assertion.params["op"]
        val, ref_error = values.resolve(
            assertion.params["value"], bound_values=bound_values, inputs=inputs)
        if ref_error is not None:
            return CheckResult("backend_state", "span_attr", False, ref_error)
        observed = [s.attributes.get(attr) for s in matching]
        try:
            ok = any(a is not None and _cmp(a, op, val) for a in observed)
        except TypeError:
            return CheckResult("backend_state", "span_attr", False,
                               f"{name}.{attr} in {observed} cannot be compared with {op} {val!r}")
        if (not ok and op in {">", ">=", "<", "<="}
                and not any(numeric_comparison.is_number(a) for a in observed)):
            return CheckResult("backend_state", "span_attr", False,
                               "observed span attribute cannot be compared with numeric ordering")
        return CheckResult("backend_state", "span_attr", ok,
                           "" if ok else f"no {name!r} span with {attr} {op} {val} (observed {attr}={observed})")
    return CheckResult("backend_state", assertion.check, False, "unknown state check")


def _cmp(a, op, b):
    """Compare two values with the given operator."""
    if op in {">", ">=", "<", "<="} and not (
            numeric_comparison.is_number(a) and numeric_comparison.is_number(b)):
        return False
    if op == ">":
        return a > b
    elif op == ">=":
        return a >= b
    elif op == "<":
        return a < b
    elif op == "<=":
        return a <= b
    elif op == "==":
        return values.equal(a, b)
    else:
        raise ValueError(f"unknown comparison operator: {op!r}")


def assert_backend_state_for(step, state, trace_id, *, state_timeout=30, interval=1,
                              now=None, sleep=None, bound_values=None, inputs=None):
    """Evaluate a step's backend-state assertions.

    * `state is None` -> visible degradation
    * missing/invalid current trace or unrelated/malformed facts -> execution error
    * otherwise poll on the assertion predicate until it holds or times out

    `bound_values` carries this step's already-resolved `bind` values, used to
    resolve any `span_attr.value` that references a bound placeholder.
    """
    span_assertions = [a for a in step.expect.backend_state
                       if a.check not in object_state_declaration.CHECKS]
    checks, skipped = [], []
    if not span_assertions:
        return checks, skipped
    if state is None:
        for a in span_assertions:
            # Resolved assertion parameters can contain sensitive binding values.
            # Preserve the unmet check and degradation without echoing its data.
            skipped.append(f"{a.check} — no StateProbe (backend-state evidence unavailable)")
        return checks, skipped
    require_trace_id(trace_id)

    # Poll on the full backend-state predicate, not merely on span-name presence.
    def _poll():
        facts = validate_state_facts(call_method("StateProbe", state, "observe", trace_id), trace_id)
        ok = all(_eval_span(a, facts, bound_values, inputs).ok for a in span_assertions)
        return (ok, facts)

    try:
        res = asyncwait.wait_until(_poll, timeout=state_timeout, interval=interval,
                                   on_timeout=asyncwait.FAIL, now=now, sleep=sleep)
    except asyncwait.WaitTimeout:
        # On timeout, report the specific failing assertions against the most
        # recent observation rather than a generic timeout marker.
        facts = validate_state_facts(call_method("StateProbe", state, "observe", trace_id), trace_id)
        for a in span_assertions:
            checks.append(_eval_span(a, facts, bound_values, inputs))
    else:
        for a in span_assertions:
            checks.append(_eval_span(a, res.value, bound_values, inputs))
    return checks, skipped


def _subset(declared, actual):
    """Return whether `declared` is contained within `actual`.

    Maps: every declared key must exist in `actual` with a subset value.
    Lists and scalars: exact, type-strict equality.

    This protects the declared transport contract while still allowing an
    adapter resolver to add undeclared request details.
    """
    if isinstance(declared, dict):
        if not isinstance(actual, dict):
            return False
        return all(k in actual and _subset(v, actual[k]) for k, v in declared.items())
    if isinstance(declared, list):
        return isinstance(actual, list) and len(declared) == len(actual) and all(
            _subset(a, b) for a, b in zip(declared, actual))
    return values.equal(declared, actual)


def _check_option_b(step, template, spec):
    """Enforce request ownership.

    A resolver may augment undeclared transport details, but it must not change
    the declared method or override/drop a declared body field. Actual-path
    mapping remains an adapter-conformance concern, not a core concern.
    """
    if type(spec) is not ports.RequestSpec:
        raise CoreTypeError.fixed("resolver must return RequestSpec")
    request_path(spec.path, {})
    require_wire_query(spec.query)
    if header_ops.business_headers(template.headers or {}) != header_ops.business_headers(spec.headers):
        raise CoreError.fixed("resolver changed declared business headers")
    if wire_query(template.query or {}) != spec.query:
        raise CoreError.fixed("resolver changed declared query; transport mapping must not invent values")
    if not file_ops.same_files(spec.files, template.files):
        raise CoreError.fixed("resolver changed declared upload files")
    if type(spec.method) is not str or step.request.method.upper() != spec.method.upper():
        raise CoreError.fixed("resolver changed declared method")
    # None and an empty mapping retain their established absent-body equivalence;
    # other falsy values must keep their actual types through ownership checks.
    declared_body = {} if template.body is None else template.body
    actual_body = {} if spec.body is None else spec.body
    if not values.equal(declared_body, actual_body):
        raise CoreError.fixed(
            "resolver changed declared business body; transport mapping must not invent values")


def _require_api_pairing(response, expected, request_trace):
    if type(response) is not ports.RecordedResponse or type(response.request) is not ports.RequestSpec:
        raise CoreTypeError.fixed("ApiDriver.send must return RecordedResponse with RequestSpec")
    if not all(_evidence_equal(getattr(response.request, field.name), getattr(expected, field.name))
               for field in dataclasses.fields(ports.RequestSpec)):
        raise CoreError.fixed("API request/response pairing mismatch")
    _require_live_response(response)
    if response.trace_id is not None and (
            type(response.trace_id) is not str or response.trace_id != request_trace):
        raise CoreError.fixed("API response trace mismatch")


def _send_verified(api, spec, session, lease, projection):
    """Preserve the outbound request before handing a copy to the driver."""
    expected = copy.deepcopy(spec)
    request_trace = expected.traceparent.split("-")[1]
    response = call_method("API request", api, "send", copy.deepcopy(expected), session)
    _require_api_pairing(response, expected, request_trace)
    protected = copy.deepcopy(response)
    if not _same_recording(protected, response):
        raise CoreError.fixed("API response changed during copy")
    # A copy hook can change both records. Check against the independent
    # request again before assigning session or local e2e correlation data.
    _require_api_pairing(protected, expected, request_trace)
    if lease is not None:
        protected.user = lease.user
        protected.session_generation = lease.generation
    if projection == "e2e":
        # A local API action shares the browser's identity namespace. This trace
        # identifies the request for observation; it cannot prove server participation.
        protected.trace_id = request_trace
        protected.request_id = secrets.token_hex(16)
    return protected


def _run_poll_step(step, template, spec, api, session, recorder, normalizer, state,
                    poll_config, now, sleep, bound_values=None, inputs=None, *, lease=None, projection="backend"):
    """Poll a step until its response assertions pass.

    The stop condition is response-only. Once the step becomes ready, evaluate
    the full expectation set against the final attempt. Each attempt gets its
    own trace identity and its own recorded RequestSpec.
    """
    attempts = {"n": 0}
    last = {}
    request_history = []

    def _attempt():
        traceparent = gen_traceparent()
        # Each attempt gets its own RequestSpec instance so earlier recordings
        # keep their original trace identity.
        attempt_spec = dataclasses.replace(copy.deepcopy(spec), traceparent=traceparent)
        resp = _send_verified(api, attempt_spec, session, lease, projection)

        resp.step_id = step.id
        resp.attempt_index = attempts["n"]
        resp.is_final = False
        resp.template_path = step.request.declared_path or step.request.path
        resp.bound_logical_path = template.path
        resp.actual_path = attempt_spec.path
        try:
            observed_status = _capture_status(step, resp)
            observed_headers = copy.deepcopy(resp.header_items)
            request_checks = _request_header_checks(spec, resp)
            norm = normalize_response(normalizer, resp)
            response_checks = [_eval_response(a, norm, bound_values, inputs, observed_status=observed_status,
                                              observed_headers=observed_headers)
                               for a in step.expect.response]
            # Only request history and the last retained response survive a poll.
            for check in request_checks + response_checks:
                check.attempt_index = resp.attempt_index
            request_history.extend(request_checks)
            ok = all(c.ok for c in response_checks)
        except Exception:
            recorder.record(copy.deepcopy(resp))
            raise
        resp.is_final = bool(ok)
        recorder.record(copy.deepcopy(resp))
        attempts["n"] += 1
        last["resp"], last["norm"], last["traceparent"] = resp, norm, traceparent
        last["status"] = observed_status
        last["checks"] = list(request_history) + response_checks
        return ok, (resp, norm, traceparent, list(request_history) + response_checks)

    timeout = poll_config.timeout if poll_config else 30
    interval = poll_config.interval if poll_config else 1
    on_timeout = asyncwait.FAIL if step.poll.on_timeout == "FAIL" else asyncwait.SKIP
    state_not_checked = [
        f"{assertion.check} — backend-state not evaluated: poll has no successful terminal response"
        for assertion in step.expect.backend_state
    ]

    try:
        result = asyncwait.wait_until(_attempt, timeout=timeout, interval=interval,
                                       on_timeout=on_timeout, now=now, sleep=sleep)
    except asyncwait.WaitTimeout:
        resp, norm, traceparent = last["resp"], last["norm"], last["traceparent"]
        response_checks = last["checks"]
        for c in response_checks:
            c.step = step.id
        trace_id = resp.trace_id or traceparent.split("-")[1]
        return StepResult(step.id, FAILED, checks=response_checks,
                          attempts=attempts["n"], trace_id=trace_id,
                          not_checked=state_not_checked,
                          response_origin=ResponseOrigin(step.id, attempts["n"] - 1, False, True)), norm

    if result.skipped:
        resp, norm, traceparent = last["resp"], last["norm"], last["traceparent"]
        trace_id = resp.trace_id or traceparent.split("-")[1]
        for check in request_history:
            check.step = step.id
        return StepResult(step.id, SKIPPED, checks=request_history, skipped=["poll timed out (SKIP)"],
                          attempts=attempts["n"], trace_id=trace_id,
                          not_checked=state_not_checked,
                          response_origin=ResponseOrigin(step.id, attempts["n"] - 1, False, True)), norm

    winning_resp, winning_norm, winning_traceparent, response_checks = result.value
    winning_resp.is_final = True

    for c in response_checks:
        c.step = step.id

    final_trace_id = winning_resp.trace_id or winning_traceparent.split("-")[1]
    # Business polling and backend-state polling use independent timing budgets.
    state_checks, skips = assert_backend_state_for(
        step, state, final_trace_id, now=now, sleep=sleep,
        bound_values=bound_values, inputs=inputs)
    for c in state_checks:
        c.step = step.id
        c.attempt_index = winning_resp.attempt_index

    status = FAILED if any(not c.ok for c in response_checks + state_checks) else PASSED
    return StepResult(step.id, status, checks=response_checks + state_checks,
                      skipped=skips, attempts=attempts["n"],
                      trace_id=final_trace_id), winning_norm


def _run_step(step, template, spec, api, session, recorder, normalizer, state,
              poll_config, now, sleep, bound_values=None, inputs=None, *, lease=None, projection="backend"):
    """Send one step request and evaluate its expectation set."""
    if step.poll is not None:
        return _run_poll_step(step, template, spec, api, session, recorder,
                               normalizer, state, poll_config, now, sleep,
                               bound_values, inputs, lease=lease, projection=projection)

    spec.traceparent = gen_traceparent()
    resp = _send_verified(api, spec, session, lease, projection)

    # Record the step identity and the three path identities used by the run.
    resp.step_id = step.id
    resp.attempt_index = 0
    resp.is_final = True
    resp.template_path = step.request.declared_path or step.request.path
    resp.bound_logical_path = template.path
    resp.actual_path = spec.path
    recorder.record(copy.deepcopy(resp))

    observed_status = _capture_status(step, resp)
    observed_headers = copy.deepcopy(resp.header_items)
    request_checks = _request_header_checks(spec, resp)
    norm = normalize_response(normalizer, resp)

    response_checks = [
        _eval_response(a, norm, bound_values, inputs, observed_status=observed_status,
                       observed_headers=observed_headers)
        for a in step.expect.response
    ]
    response_checks = request_checks + response_checks
    if step.request_asserted:
        response_checks.insert(0, CheckResult("request", "request", True,
            "declared transport request sent; UI behavior is not checked"))
    for c in response_checks:
        c.step = step.id

    trace_id = resp.trace_id or spec.traceparent.split("-")[1]

    # Business polling and backend-state polling use independent timing budgets.
    state_checks, skips = assert_backend_state_for(
        step, state, trace_id, now=now, sleep=sleep,
        bound_values=bound_values, inputs=inputs)
    for c in state_checks:
        c.step = step.id

    status = FAILED if any(not c.ok for c in response_checks + state_checks) else (PASSED if response_checks + state_checks else "COMPLETED")
    return StepResult(step.id, status, checks=response_checks + state_checks,
                      skipped=skips, attempts=1, trace_id=trace_id), norm


def _capture_status(step, response):
    """Capture the transport value before normalization, when it is required."""
    observed = getattr(response, "status", None)
    if any(a.check in http_status.CHECKS for a in step.expect.response):
        return http_status.require_observed(observed)
    return observed


def _request_header_checks(spec, response):
    if not spec.headers:
        return []
    ok = header_ops.match_headers(spec.headers, response.request_header_items)
    return [CheckResult("request", "headers", ok,
                        "" if ok else "actual request business headers differ from their declaration")]


def _require_live_response(response):
    """Never promote an explicitly marked fixture into live provider evidence."""
    if response.mock_fixture_id is not None:
        raise CoreError.fixed("live API response cannot contain a mock fixture marker")


def execute_api_step(scenario, step, *, api, state, recorder, resolve_request,
                     normalizer, auth=None, session=_NO_SESSION, poll_config=None,
                     now=None, sleep=None, bound_values=None, session_lease=None,
                     object_state=None, projection="backend", observed_types=None):
    """Execute a prepared explicit request (also reused by the e2e loop)."""
    if step.action == "request" and step.expect.frontend:
        raise CoreError.fixed("direct API action with UI assertions is not supported")
    file_ops.preflight(scenario, api, api_requests_only=projection != "backend")
    if step.request is not None and step.request.files is not None:
        if (step.poll is not None or not (
                step.action == "request" and not step.request_asserted
                or projection == "backend" and step.action == "click" and step.request_asserted)):
            raise CoreError.fixed("uploads require an explicit API action or projected click request")
        file_ops.require_files(step.request.files)
        file_ops.require_text_body(step.request.body, step.request.files)
        capability = call_external("API file upload capability", getattr, api, "supports_file_upload", None)
        if not callable(capability) or _call_action_port("API file upload capability", capability) is not True:
            raise CoreError.fixed("API file upload capability not supported")
    if session is _NO_SESSION:
        manager = SessionManager(scenario, auth)
        manager.preflight()
        session_lease = manager.acquire(scenario.effective_user(step), new=step.session == "new")
        session = session_lease.credentials
    template = step.request
    if template is None:
        raise CoreError.fixed("request action has no request")
    # Supply only operation data, with no shared containers or expectations.
    # Keep the prepared request separate for the ownership check below.
    action = ports.RequestAction(
        method=template.method, path=template.path,
        body=copy.deepcopy(template.body), query=copy.deepcopy(template.query),
        headers=copy.deepcopy(template.headers),
        files=copy.deepcopy(template.files),
    )
    spec = _call_action_port("Request resolver", resolve_request, action)
    if type(spec) is not ports.RequestSpec:
        raise CoreTypeError.fixed("resolver must return RequestSpec")
    file_ops.require_files(spec.files)
    # The resolver can retain its result or alias the supplied action containers.
    # Own it first, then validate the actual snapshot that will be executed.
    # A copy hook must not change the business request after it passes checks.
    spec = copy.deepcopy(spec)
    _check_option_b(step, template, spec)
    result, norm = _run_step(step, template, spec, api, session, recorder, normalizer,
                            state, poll_config, now, sleep, bound_values, scenario.inputs,
                            lease=session_lease, projection=projection)
    terminal = (result.status != SKIPPED and not (
        result.response_origin is not None and result.response_origin.timed_out))
    if terminal:
        apply_object_observation(result, step, object_state, projection=projection,
            user=scenario.effective_user(step), observed_types=observed_types,
            session_generation=session_lease.generation if session_lease is not None else None,
            bound_values=bound_values, inputs=scenario.inputs, poll_config=poll_config,
            now=now, sleep=sleep)
    return result, norm


def apply_object_observation(result, step, probe, *, projection, user,
                             session_generation, observed_types, bound_values=None, inputs=None,
                             poll_config=None, now=None, sleep=None):
    """Keep response results and earlier snapshots when observation acquisition fails."""
    try:
        result.object_poll = object_observation.poll_metadata(step, poll_config)
        checks, skipped = object_observation.observe(
            step, probe, result.trace_id, projection=projection, user=user,
            session_generation=session_generation, observations=result.state_observations,
            observed_types=set() if observed_types is None else observed_types,
            bound_values=bound_values, inputs=inputs, poll_result=result.object_poll,
            now=now, sleep=sleep)
    except object_observation.ObservationError as exc:
        result.status, result.detail = ERROR, diagnostic(exc, "Object observation")
        checks = exc.completed_checks
    else:
        result.skipped.extend(skipped)
    if step.poll is not None:
        for check in checks:
            check.attempt_index = result.attempts - 1
    result.checks.extend(checks)
    if result.status == ERROR:
        return
    if result.object_poll is not None and result.object_poll.outcome == "timeout":
        result.status = FAILED
        result.detail = "Object state observation deadline expired"
    elif any(not check.ok for check in result.checks):
        result.status = FAILED
    elif result.checks and result.status == "COMPLETED":
        result.status = PASSED


def run(scenario, *, auth, api, state, recorder, resolve_request, normalizer,
        poll_config=None, now=None, sleep=None, object_state=None, flow_execution=None):

    recorder = ProtectedRecorder(recorder)
    step_results = []
    observed_types = set()  # Shared across Flow nodes, local to this backend execution.
    prior_norms = {}
    flow = FlowState()
    sessions = SessionManager(scenario, auth)
    # Validate the complete flow before authentication, waits, mapping or sends.
    # A later unsupported step must not allow earlier steps to have side effects.
    unsupported = None
    if any(s.action == "request" and s.expect.frontend for s in scenario.steps):
        unsupported = "direct API action with UI assertions is not supported"
    elif any(s.request is None and (s.expect.backend_state or s.expect.response) for s in scenario.steps):
        unsupported = "requestless backend_state has no correlation source"
    if unsupported is None:
        try:
            ensure_bound_run_values(scenario)
            file_ops.preflight(scenario, api)
            for step in scenario.steps:
                object_state_declaration.require_poll(step)
            sessions.preflight()
        except Exception as exc:
            unsupported = diagnostic(exc, "Backend preflight")
    for step in scenario.steps:
        user = scenario.effective_user(step)
        flow_blocked = None
        if flow_execution is not None:
            flow_blocked = flow_execution.before(step, scenario, step_results, prior_norms)
            if flow_execution.changed:
                prior_failures = flow.failures
                flow = FlowState()
                flow.failures = list(prior_failures)
        if flow_blocked is not None:
            step_results.append(flow_blocked)
            continue
        blocked = flow.blocked(step)
        if blocked is not None:
            blocked.user = user
            step_results.append(blocked)
            continue
        norm = None
        bound_values = {}
        resolved_bindings = {}
        prepared_ok = False
        lease = None
        try:
            if unsupported:
                raise CoreError.fixed(unsupported)
            if step.action == "wait":
                _, bound_values = binding.prepare_step(step, scenario, prior_norms)
                prepared_ok = True
                resolved_bindings = dict(bound_values)
                lease = sessions.acquire(user, new=step.session == "new")
                call_external("Wait", sleep or time.sleep, step.duration / 1000)
                sr = StepResult(step.id, "COMPLETED", not_checked=(
                    ["UI checks are outside backend projection"] if step.expect.frontend else []),
                    user=user, session_generation=lease.generation)
                sr.resolved_bindings = resolved_bindings
                flow.finish(step, sr)
                step_results.append(sr)
                continue
            if step.request is None:
                sr = StepResult(step.id, "NOT_APPLICABLE",
                    not_checked=["UI action/checks are outside backend projection"] + (
                        ["object_id selection is outside backend projection"] if step.object_id is not None else []), user=user)
                flow.finish(step, sr)
                step_results.append(sr)
                continue
            prepared, bound_values = binding.prepare_step(step, scenario, prior_norms)
            prepared_ok = True
            resolved_bindings = dict(bound_values)
            lease = sessions.acquire(user, new=step.session == "new")
            sr, norm = execute_api_step(scenario, prepared, api=api, state=state,
                recorder=recorder, resolve_request=resolve_request, normalizer=normalizer,
                session=lease.credentials, session_lease=lease, poll_config=poll_config, now=now, sleep=sleep,
                bound_values=bound_values, object_state=object_state, observed_types=observed_types)
            if step.action != "request" or step.expect.frontend:
                sr.not_checked.append("UI actions/checks are outside backend projection")
            if step.object_id is not None:
                sr.not_checked.append("object_id selection is outside backend projection")
        except binding.DependencyUnavailable as exc:
            sr = (StepResult(step.id, BLOCKED, detail=binding.dependency_detail(exc),
                             blocked_by=exc.sources) if not prepared_ok and binding.is_dependency(exc)
                  else StepResult(step.id, ERROR, detail=diagnostic(exc, "Backend step")))
            norm = None
        except Exception as exc:
            sr = StepResult(step.id, ERROR, detail=diagnostic(exc, "Backend step"))
            norm = None
        sr.resolved_bindings = resolved_bindings
        sr.user = user
        sr.session_generation = lease.generation if lease is not None else None
        flow.finish(step, sr, norm)
        step_results.append(sr)
        if norm is not None:
            prior_norms[step.id] = norm

    try:
        recordings = recorder.responses()
    except Exception as exc:
        step_results.append(StepResult("_recorder", ERROR, detail=diagnostic(exc, "Recorder")))
        recordings = []
    if flow_execution is not None:
        flow_execution.finish(step_results, prior_norms)
    domain = DomainResult(projection="backend", steps=step_results, provider_recordings=recordings)
    return attach(domain, scenario)
