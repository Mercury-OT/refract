"""Contract projection.

Diff the declaration's consumer contract against the provider contract built
from real recordings.

This projection issues no requests of its own: it only reads recordings the
backend projection already produced, so it needs no browser and no network. It
is therefore not runnable on its own — see `runner.run_scenario`.

Multi-step and templated requests are matched by their declared transport
identity: `(step_id, method, template_path)`. Bound and adapter-resolved paths
remain recording evidence, but do not change which declared endpoint a provider
response satisfies.
"""
from refracto.contract import store
from refracto.errors import CoreError, diagnostic
from refracto.declaration import object_state, values
from refracto.declaration.run_values import ensure_bound_run_values
from refracto.inventory import declared
from refracto.report import (CheckResult, DomainResult, StepResult, PASSED, FAILED,
                            ERROR, BLOCKED, NOT_APPLICABLE, SKIPPED, COMPLETED)


def _execution_provenance(scenario, recordings, execution_steps, flow_blocks=None):
    """Validate core execution metadata before trusting an unexecuted outcome."""
    if execution_steps is None:
        if any(step.session == "new" for step in scenario.steps):
            raise CoreError.fixed("session replacement requires backend execution provenance for contract checking")
        return ({step.id: 0 if scenario.effective_user(step) is None else 1
                 for step in scenario.steps}, {})
    declarations = {step.id: step for step in scenario.steps}
    positions = {step.id: index for index, step in enumerate(scenario.steps)}
    outcomes = {}
    generations, unexecuted, seen_steps = {}, {}, set()
    recorded_steps = {record.step_id for record in recordings}
    statuses = {PASSED, FAILED, ERROR, BLOCKED, NOT_APPLICABLE, SKIPPED, COMPLETED}
    for result in execution_steps:
        declaration = declarations.get(result.step_id)
        if declaration is None or result.step_id in seen_steps or result.status not in statuses:
            raise CoreError.fixed("missing, duplicate or invalid backend execution provenance")
        seen_steps.add(result.step_id)
        outcomes[result.step_id] = result
        if result.user != scenario.effective_user(declaration):
            raise CoreError.fixed("backend execution user differs from declaration")
        if result.status in (BLOCKED, NOT_APPLICABLE):
            if (result.step_id in recorded_steps or result.session_generation is not None
                    or result.response_origin is not None or result.trace_id is not None
                    or result.checks or result.resolved_bindings):
                raise CoreError.fixed("unexecuted backend provenance contradicts recorded execution")
            if result.status == NOT_APPLICABLE and declaration.request is not None:
                raise CoreError.fixed("request-bearing step cannot have not-applicable backend provenance")
            if declaration.request is not None:
                unexecuted[result.step_id] = StepResult(
                    result.step_id, BLOCKED, user=result.user,
                    detail="backend step was not executed; no provider response was evaluated",
                    blocked_by=list(result.blocked_by))
            continue
        if result.session_generation is not None:
            if (type(result.session_generation) is not int
                    or (result.session_generation != 0 if result.user is None else result.session_generation < 1)):
                raise CoreError.fixed("invalid backend session generation provenance")
            generations[result.step_id] = result.session_generation
    if seen_steps != set(declarations):
        raise CoreError.fixed("missing backend execution provenance")
    for step_id in unexecuted:
        causes = outcomes[step_id].blocked_by
        # Generated parameter IDs may disagree without depending on an earlier
        # response. Prove that exact conflict from this frozen run declaration;
        # an empty cause list alone is never sufficient blocking evidence.
        if type(causes) is list and not causes and _conflicting_object_ids(scenario, declarations[step_id]):
            continue
        # run_flow supplies only blocks already established by its own frozen
        # entry snapshot or Scenario boundary. Ordinary standalone provenance
        # retains its existing same-Scenario dependency/continuation checks.
        if flow_blocks is not None and step_id in flow_blocks:
            if tuple(causes) != tuple(flow_blocks[step_id]) or not causes:
                raise CoreError.fixed("Flow blocked provenance differs from its execution snapshot")
            continue
        if (type(causes) is not list or not causes
                or any(type(cause) is not str or cause not in declarations
                       or positions[cause] >= positions[step_id] for cause in causes)):
            raise CoreError.fixed("blocked backend provenance has no valid earlier cause")
        stopped = len(causes) == 1 and (
            outcomes[causes[0]].status in (ERROR, SKIPPED)
            or (outcomes[causes[0]].status == FAILED
                and declarations[causes[0]].on_failure == "stop"))
        dependencies = {binding.from_step for binding in declarations[step_id].bind}
        if not stopped and not set(causes).issubset(dependencies):
            raise CoreError.fixed("blocked backend provenance contradicts continuation policy")
    return generations, unexecuted


def _conflicting_object_ids(scenario, step):
    if step.object_poll is None:
        return False

    def concrete(value):
        result, error = values.resolve(value, inputs=scenario.inputs)
        if error is not None:
            raise ValueError()
        return result

    try:
        object_state.require_poll(step, concrete)
    except object_state.PollSelectionError:
        return True
    except (ValueError, KeyError, TypeError):
        pass
    return False


def _global_error(exc, groups, not_checked):
    candidates = tuple(item for group in groups.values() for item in group)
    error = StepResult("contract", ERROR, detail=diagnostic(exc, "Contract"),
                       declared_checks=candidates)
    return DomainResult("contract", steps=[error], not_checked=not_checked)


def run(scenario, provider_recordings, normalizer, *, execution_steps=None,
        flow_blocks=None) -> DomainResult:
    groups = {step.id: declared(step, "contract") for step in scenario.steps}
    not_checked = [f"{step.id}: {check} is outside contract scope"
                   for step in scenario.steps
                   for check in dict.fromkeys(a.check for a in step.expect.backend_state
                                              if a.check in object_state.CHECKS)]
    not_checked.extend(f"{step.id}: object_id selection is outside contract scope"
                       for step in scenario.steps if step.object_id is not None)
    not_checked.extend(f"{step.id}: key press is outside contract scope"
                       for step in scenario.steps if step.action == "press")
    not_checked.extend(f"{step.id}: hover is outside contract scope"
                       for step in scenario.steps if step.action == "hover")
    not_checked.extend(f"{step.id}: file selection is outside contract scope"
                       for step in scenario.steps if step.action == "select_file")
    not_checked.extend(f"{step.id}: object_poll is outside contract scope"
                       for step in scenario.steps if step.object_poll is not None)
    try:
        ensure_bound_run_values(scenario)
        from refracto.files import preflight
        preflight(scenario, capability=False)
    except ValueError as exc:
        return _global_error(exc, groups, not_checked)
    consumer = store.consumer_contract(scenario)
    if not consumer.entries or not any(step.request and step.expect.response for step in scenario.steps):
        return DomainResult(projection="contract", steps=[], not_checked=not_checked)
    try:
        generations, unexecuted = _execution_provenance(scenario, provider_recordings, execution_steps, flow_blocks)
        provider = store.provider_contract(provider_recordings, normalizer,
            required_status_keys=frozenset(key for key, shape in consumer.entries.items()
                                           if shape.allowed_http_statuses is not None),
            required_users={(step.id, step.request.method, step.request.path): scenario.effective_user(step)
                            for step in scenario.steps if step.request is not None},
            required_files={(step.id, step.request.method, step.request.path): step.request.files
                            for step in scenario.steps if step.request is not None},
            required_sessions=generations)
    except Exception as exc:
        return _global_error(exc, groups, not_checked)
    mismatches, errors, evaluated = [], [], []
    for key, requirement in consumer.entries.items():
        if key[0] in unexecuted:
            unexecuted[key[0]].declared_checks = groups[key[0]]
            continue
        try:
            bound_values = store.provider_binding_values(scenario, provider, step_ids={key[0]})
            mismatches.extend(store.diff(
                store.Contract({key: requirement}), provider, inputs=scenario.inputs,
                bound_values_by_step=bound_values))
            evaluated.append(key[0])
        except Exception:
            # This consumer cannot be evaluated honestly. Preserve its error,
            # but do not discard independent observations from other endpoints.
            errors.append(StepResult(key[0], ERROR, declared_checks=groups[key[0]],
                detail="provider response dependency or evidence is unavailable for contract checking"))

    # A diff describes a group. It never supplies individual assertion verdicts.
    inventory = tuple(item for step_id in evaluated for item in groups[step_id])
    if not mismatches:
        checks = [CheckResult("contract", "diff", True, "no drift", step="contract",
                              declarations=inventory)]
        status = PASSED
    else:
        checks = []
        for mismatch in mismatches:
            details = [f"{mismatch.endpoint}:"]
            if mismatch.missing_fields:
                details.append(f"missing {set(mismatch.missing_fields)}")
            if mismatch.unexpected_fields:
                details.append(
                    f"unexpected fields {sorted(mismatch.unexpected_fields)}")
            if mismatch.note:
                details.append(mismatch.note)
            for field_name, (expected, observed) in mismatch.wrong_values.items():
                details.append(
                    f"field={field_name!r} expected={expected!r} observed={observed!r}")
            for field_name, error in mismatch.value_errors.items():
                details.append(f"field={field_name!r} {error}")
            details.extend(mismatch.collection_errors)
            details.extend(mismatch.header_errors)
            details.extend(mismatch.field_errors)
            checks.append(CheckResult(
                "contract",
                "diff",
                False,
                " ".join(details),
                step=mismatch.endpoint[0] or "contract",
                declarations=groups[mismatch.endpoint[0]],
            ))
        status = FAILED

    summary = [StepResult("contract", status, checks=checks, declared_checks=inventory)] if evaluated else []
    return DomainResult(projection="contract",
                        steps=errors + summary + list(unexecuted.values()),
                        not_checked=not_checked)
