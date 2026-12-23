// Presentation joins only. Outcomes, scope and omission reasons belong to core.
export const projections = {e2e: 'E2E', frontend: 'Frontend', backend: 'Backend', contract: 'Contract'};
export const points = {frontend: 'UI', request: 'RQ', response: 'RS', backend_state: 'BE', contract: 'CT'};

export function value(v, plan = {}) {
    if (v === undefined) return 'Not exported';
    if (v === null || typeof v !== 'object') return JSON.stringify(v);
    switch (v.kind) {
    case 'withheld': return 'Not exported';
    case 'withheld-container': return 'References only · ' + v.references.map(x => value(x, plan)).join(', ');
    case 'literal': return JSON.stringify(v.value);
    case 'list': return '[' + v.items.map(x => value(x, plan)).join(', ') + ']';
    case 'object': return '{' + Object.entries(v.entries).map(([k,x]) => JSON.stringify(k) + ': ' + value(x, plan)).join(', ') + '}';
    case 'concat': return 'concat(' + v.parts.map(x => value(x, plan)).join(', ') + ')';
    case 'run-value': return 'run.' + v.from_run + (v.offset ? ' ' + JSON.stringify(v.offset) : '');
    case 'reference':
        if (v.from_flow) return 'flow.' + v.from_flow;
        if (v.from_parameter) {
            const ref = plan.parameters?.[v.from_parameter];
            if (ref?.from_flow) return 'flow.' + ref.from_flow;
            const source = plan.parameter_origins?.[v.from_parameter];
            return [source?.include_step_id, 'parameter', source?.name || v.from_parameter].filter(Boolean).join('.');
        }
        return [v.from_step, v.response_field,
            v.matching && 'unique(' + Object.entries(v.matching).map(([k,x]) => k + '=' + value(x, plan)).join(', ') + ')',
            v.key ?? v.member_field].filter(x => x != null).join('.');
    default: return JSON.stringify(v);
    }
}

export function requestText(req, plan) {
    if (!req) return '';
    return req.method + ' /' + req.path.map(x => x.kind === 'literal'
        ? typeof x.value === 'string' ? x.value : JSON.stringify(x.value)
        : '{' + value(x, plan) + '}').join('/');
}

function describe(step, loc, plan) {
    if (loc.point === 'request') {
        if (loc.check === 'headers') return {title:'headers', expected:'Not exported'};
        return {title:'request', expected:requestText(step.expect?.request, plan)};
    }
    const group = loc.point === 'frontend' ? 'ui' : loc.point;
    const decl = step.expect?.[group]?.[loc.index];
    if (!decl || decl.check !== loc.check) return {title:loc.check, expected:'Not exported'};
    const params = Object.entries(decl).filter(([k]) => k !== 'check');
    const label = ['field','anchor','object','span','header'].map(k => decl[k])
        .filter(Boolean).map(x => x.kind === 'literal' ? x.value : value(x, plan)).join(' · ');
    const title = loc.check + (label ? ' · ' + label : '');
    const expected = params.map(([k,x]) => k + ' = ' + value(x, plan)).join('\n') || loc.check;
    return {title, expected};
}

function observed(row, check, i, grouped) {
    const diff = row.local?.differences?.find(x => x.check_index === i);
    let actual = 'Not exported';
    if (diff) actual = diff.present ? JSON.stringify(diff.value) : 'Field missing';
    return {
        title:check.check, point:check.point, location:check.step,
        attempt:check.attempt_index, actual, grouped,
        links:check.declarations, status:check.ok === true ? 'PASSED' : check.ok === false ? 'FAILED' : null,
    };
}

function rowModel(row, source, locations, plan) {
    const checks = locations.map(loc => ({
        ...describe(source.get(loc.step_id) || {}, loc, plan), loc, results:[]
    }));
    const other = [];
    for (const [i, check] of (row?.checks || []).entries()) {
        const [link] = check.declarations;
        const grouped = check.point === 'contract' || check.declarations.length > 1;
        const entry = !grouped && link && checks.find(({loc}) =>
            loc.step_id === link.step_id && loc.point === link.point &&
            loc.index === link.index && loc.check === link.check);
        const result = observed(row, check, i, grouped);
        if (entry) entry.results.push(result);
        else other.push({title:(grouped ? 'Group · ' : '') + check.check,
            expected:grouped ? 'Response group' : 'Not exported', results:[result]});
    }
    return [...other, ...checks];
}

export function reportModes(doc) {
    const nodes = doc.report?.scenarios || (doc.report ? [doc.report] : []);
    return [...new Set(nodes.flatMap(n => n.domains.map(d => d.projection)))];
}

export function viewOf(doc, projection, scopes) {
    if (!doc) return [];
    if (doc.export_version !== 1 || !['flow','scenario'].includes(doc.kind)) {
        throw Error('Unsupported document version');
    }
    const d = doc.declaration, flow = doc.kind === 'flow', plan = flow ? d.execution : d;
    const source = new Map(plan.steps.map(s => [s.id, s]));
    const calls = flow ? d.scenarios : [{id:plan.scenario, scenario:plan.scenario, step_ids:[...source.keys()]}];
    return calls.map(call => {
        const result = flow ? doc.report?.scenarios.find(r => r.node_id === call.id) : doc.report;
        const domain = result?.domains.find(x => x.projection === projection);
        const rows = [];
        function add(step, raw, locs) {
            const id = raw?.step_id ?? step.id;
            const checks = rowModel(raw, source, locs, plan);
            const action = typeof step?.do === 'string' ? step.do : step?.do?.request?.method;
            const title = flow && step ? id.slice(call.id.length + 1) : id;
            rows.push({id, title, action, step, raw, checks});
        }
        if (domain) {
            for (const raw of domain.steps) {
                const group = projection === 'contract' && raw.step_id === 'contract';
                add(group ? null : source.get(raw.step_id), raw, raw.declared_checks);
            }
        }
        // Keep authored actions visible even if no result was emitted. Contract
        // groups already list their source positions together, never split them.
        if (!domain || projection !== 'contract') {
            const known = new Set(rows.map(x => x.id));
            for (const id of call.step_ids) {
                if (known.has(id)) continue;
                const step = source.get(id);
                add(step, null, scopes?.[projection]?.[id] ?? step.declared_checks);
            }
        }
        const issues = [];
        rows.forEach((row, ri) => {
            const prior = issues.length;
            row.checks.forEach((check, ci) => {
                for (const obs of check.results) {
                    if (obs.status === 'FAILED') issues.push({ri, ci, check, obs});
                }
            });
            if (row.raw?.status === 'ERROR' || (row.raw?.status === 'FAILED' && prior === issues.length))
                issues.push({ri, ci:null});
        });
        return {call, result, domain, rows, issues, plan,
            users:flow ? [...new Set(Object.values(call.with_users))] : d.users};
    });
}
