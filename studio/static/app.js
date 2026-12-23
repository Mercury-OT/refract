import {points, projections, reportModes, requestText, value, viewOf} from './model.js';

const $ = id => document.getElementById(id);
const css = document.documentElement.style;
const body = document.body;
const glyphs = {
    left:'M3 4h18v16H3z M9 4v16', right:'M3 4h18v16H3z M15 4v16',
    focus:'M4 9V4h5 M15 4h5v5 M20 15v5h-5 M9 20H4v-5',
    fit:'M4 9V4h5 M15 4h5v5 M20 15v5h-5 M9 20H4v-5 M8 9h8v6H8z',
    hand:'M6 13V7a1.5 1.5 0 0 1 3 0v4-7a1.5 1.5 0 0 1 3 0v7-8a1.5 1.5 0 0 1 3 0v8-6a1.5 1.5 0 0 1 3 0v10a7 7 0 0 1-12 5l-4-5q-1-3 2-2l3 3',
    pointer:'M4 3l16 9-7 1.5L10 21z', minus:'M5 12h14', plus:'M5 12h14M12 5v14',
    theme:'M20 15A9 9 0 0 1 9 3a9 9 0 1 0 11 12Z',
    sun:'M8 12a4 4 0 1 1 8 0 4 4 0 1 1-8 0M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1 1m12 12 1 1M5 19l1-1M18 6l1-1',
    play:'M6 4v16l13-8Z', back:'M20 12H4m7-7-7 7 7 7', close:'M6 6l12 12M18 6 6 18',
    flow:'M3 4h6v5H3z M15 15h6v5h-6z M9 6.5h7a3 3 0 1 1 0 6H8a2.5 2.5 0 1 0 0 5h7',
    scenario:'M4 5h16v14H4z M4 10h16', down:'M6 9l6 6 6-6', next:'M9 6l6 6-6 6',
    grid:'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
    user:'M8 7a4 4 0 1 0 8 0 4 4 0 0 0-8 0M5 21a7 7 0 0 1 14 0',
    e2e:'M2 12a3 3 0 1 0 6 0 3 3 0 1 0-6 0M16 12a3 3 0 1 0 6 0 3 3 0 1 0-6 0M8 12h8m-4-3 4 3-4 3',
    backend:'M3 4h18v6H3z M3 14h18v6H3z M6 7h2M6 17h2',
    frontend:'M3 4h18v13H3z M12 17v3M8 20h8', contract:'M5 3h9l5 5v13H5z M14 3v5h5M8 14l3 3 5-6',
    refresh:'M20 11a8 8 0 1 0-2 7 M20 5v6h-6', history:'M4 6v5h5M4 11a8 8 0 1 1 2 7M12 8v5l3 1',
    log:'M3 4h18v16H3z M6 9l3 3-3 3M12 15h5', expand:'M7 8l5-5 5 5M7 16l5 5 5-5',
    collapse:'M7 3l5 5 5-5M7 21l5-5 5 5', check:'M4 13l5 5L20 6',
    blocked:'M3 12a9 9 0 1 1 18 0 9 9 0 1 1-18 0M6 6l12 12',
    error:'M12 3L2 20h20z M12 9v4m0 3v.2', arrow:'M3 12h17m-6-5 6 5-6 5'
};
const icon = k => `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${glyphs[k] || ''}"/></svg>`;
const esc = input => String(input ?? '').replace(/[&<>"']/g, c => ({
    '&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'
})[c]);
const cut = text => `<span class="cut" title="${esc(text)}">${esc(text)}</span>`;
const button = (key, label) => `<button data-act="${key}">${label}</button>`;
const kv = (name, text) => `<div class="pair"><span>${esc(name)}</span><code>${esc(text)}</code></div>`;
const time = record => new Date(record.started).toLocaleString(undefined, {month:'short', day:'numeric', hour:'2-digit',minute:'2-digit',second:'2-digit', hour12:false});
const local = record => record?.profile === 'full-local';
const smallWindow = window.matchMedia('(max-width: 1000px)');
const isNarrow = () => smallWindow.matches;
const statusIcon = s => ({PASSED:'check', FAILED:'close', ERROR:'error', BLOCKED:'blocked', COMPLETED:'check'})[s];
const badge = (s, label) => s ? `<span class="badge" data-status="${esc(s)}" title="${esc(s)}">${icon(statusIcon(s) || 'minus')}${esc(label ?? s.replaceAll('_',' ').toLowerCase())}</span>` : '';
let catalog = [], history = [], view, draft, cards = [], tab = 'run-log', busy = false;
let folded = new Set(), filter = '', projectionFilter = '', manualZoom = null, zoom = 1;
const doc = () => view?.document;
const current = () => cards[view?.node];
const entryFor = key => catalog.find(item => item.key === key);
const targets = () => (entryFor(view?.key)?.targets || []).filter(t => t.projections.includes(view.mode));
const msg = {
    declaration_changed:'Source changed. Reload the project and review before running.',
    declaration_invalid:'This declaration is invalid. Reload the project.',
    run_busy:'A run is already active.', invalid_selection:'Target or projection unavailable.',
    invalid_report:'This saved report is unavailable or incompatible.',
    history_write_failed:'Report could not be saved. Check the target before retrying.',
    execution_timeout:'Run timed out. Check the target before retrying.',
    execution_failed:'Execution failed. Check the target before retrying.',
    history_unavailable:'Local history unavailable.', unknown_entry:'File unavailable. Reload the project.'
};
async function api(name, payload={}) {
    const response = await fetch('/api/' + name, {
        method:'POST', headers:{'Content-Type':'application/json',
            'X-Studio-Token':document.querySelector('meta[name=studio-token]').content},
        body:JSON.stringify(payload)
    });
    const text = await response.text();
    let result;
    try { result = parseSnapshot(text); }
    catch { throw Error('Cannot read the report exactly. Use a current browser or reload Studio.'); }
    if (!response.ok) throw new Error(msg[result.error] || 'Studio request failed.');
    return result;
}
// A failed strict comparison can differ only in numeric type or a single
// integer digit. Preserve core's decimal tokens, including in nested values.
function parseSnapshot(text) {
    return JSON.parse(text, (key, v, context) => {
        if (typeof v !== 'number') return v;
        if (!context?.source) throw Error('Numeric source unavailable');
        return context.source === JSON.stringify(v) ? v : JSON.rawJSON(context.source);
    });
}
function notice(error) {
    $('notice').textContent = error.message || 'Request failed.';
    $('notice').hidden = false;
}
function initialize(item, mode) {
    const options = item.targets.flatMap(t => t.projections);
    const projection = options.includes(mode) ? mode : options[0] || 'e2e';
    return {key:item.key, name:item.name, kind:item.kind, mode:projection, document:item.document,
        scopes:item.scopes, error:item.error, node:0, step:null, opened:new Set(), issues:new Set(), checks:new Set()};
}
function rebuild() {
    cards = view ? viewOf(doc(), view.mode, view.scopes) : [];
}
function firstSelection() {
    rebuild();
    view.node = 0;
    view.step = null;
    view.checks.clear();
    view.issues.clear();
    view.opened.clear();
    if (cards.reduce((sum,c) => sum + c.rows.length,0) <= 10) cards.forEach((c,i) => view.opened.add(i));
    for (const [i,c] of cards.entries()) if (c.issues.length) view.issues.add(i);
    const issue = cards.findIndex(c => c.issues.length);
    if (issue >= 0) {
        view.node = issue;
        const {ri,ci} = current().issues[0];
        view.step = ri;
        if (ci != null) view.checks.add(ci);
        view.opened.add(issue);
    }
}
function showItem(item, mode) {
    if (!item || busy) return;
    $('notice').hidden=true;
    view = initialize(item, mode);
    draft = null;
    manualZoom = null;
    tab = 'run-log';
    firstSelection();
    if (isNarrow()) body.classList.add('no-left');
    render(true);
}
async function reload() {
    if (busy || draft) return;
    busy = true;
    try {
        const result = await api('catalog');
        history = (await api('history')).records;
        catalog = result.entries;
        $('root').innerHTML = icon('grid') + cut(result.project);
        busy = false;
        const selected = entryFor(view?.key) || catalog.find(e => e.document) || catalog[0];
        if (selected) showItem(selected, view?.mode);
        else {view=null;cards=[];render();}
        renderRows();
    } catch(e) { notice(e); }
    finally { busy = false; header(); }
}

function header() {
    const snapshot = Boolean(draft);
    const modes = reportModes(doc() || {});
    $('project').innerHTML = icon(view?.kind || 'flow') + cut(view?.name || 'Studio') + icon('down');
    $('modes').innerHTML = Object.entries(projections).map(([k,name]) => {
        const allowed = entryFor(view?.key)?.targets.some(t => t.projections.includes(k));
        const reason = snapshot ? 'Snapshot' : allowed ? 'View and run' : 'Inspect declarations only';
        return `<button aria-pressed="${k === view?.mode}" data-projection="${k}" title="${reason} · ${name}"
            ${!doc() || busy || snapshot && !modes.includes(k) ? 'disabled':''}>
            ${icon(k)}${name}${modes.includes(k) ? '<i></i>' : ''}</button>`;
    }).join('');
    $('local-warning').hidden = !local(view?.record);
    $('back').hidden = !snapshot;
    $('back').disabled = busy;
    $('run').hidden = snapshot;
    $('refresh').disabled = busy || snapshot;
    $('run').disabled = busy || !doc() || !targets().length;
    $('run').title = !doc() ? 'Choose a valid declaration' : targets().length ? 'Choose target and run' : 'No configured target supports this projection';
    $('run').innerHTML = busy ? 'Working…' : icon('play') + (view?.kind === 'flow' ? 'Run Flow' : 'Run Scenario');
    $('theme').innerHTML = icon(document.documentElement.dataset.theme === 'dark' ? 'theme' : 'sun');
    for (const side of ['left','right','focus']) $(side).setAttribute('aria-pressed',String(body.classList.contains(side==='focus' ? side : 'no-'+side)));
}
function navigatorTree() {
    const q = $('search').value.toLowerCase().trim();
    $('catalog').innerHTML = ['flow','scenario'].map(kind => {
        let count = 0;
        const items = catalog.map((item,i) => {
            const selected = item.key === view?.key;
            const document = selected ? doc() : item.document;
            const name = selected ? view.name : item.name;
            const calls = document?.declaration.scenarios || [];
            if (item.kind !== kind || ![name,item.key,...calls.map(n=>n.scenario)].some(s=>s.toLowerCase().includes(q))) return '';
            count++;
            const opened = !folded.has(item.key);
            const toggle = calls.length ? `<button data-fold="${i}" aria-expanded="${opened}" aria-label="Toggle ${esc(name)}">${icon(opened?'down':'next')}</button>` : icon('scenario');
            const branches = !opened ? '' : calls.map((n,j) =>
                `<button class="branch" data-item="${i}" data-node="${j}" aria-pressed="${selected && j===view.node}">${cut(n.id)}</button>`).join('');
            return `<div class="leaf">${toggle}<button aria-current="${selected}" data-item="${i}" data-key="${esc(item.key)}" title="${esc(item.key)}">
                ${cut(name)}${item.error?icon('error'):calls.length ? '<small>'+calls.length+'</small>':''}</button></div>
                ${branches ? '<div class="branches">'+branches+'</div>':''}`;
        }).join('');
        const tools = kind === 'flow' && count ? button('expand',icon('expand'))+button('collapse',icon('collapse')) : '';
        return `<section><h3>${kind==='flow'?'Flows':'Scenarios'}<small>${count}</small>${tools}</h3>
            ${items||'<p>No matches</p>'}</section>`;
    }).join('');
    for (const name of ['expand','collapse']) {
        const b = document.querySelector('[data-act='+name+']');
        if (b) b.title = name==='expand'?'Expand all flows':'Collapse all flows';
    }
}


function dots(checks) {
    // Color describes the recorded checks at one point, never the enclosing Step.
    return Object.entries(points).map(([p, abbr]) => {
        const matches = checks.filter(x => (x.loc?.point || x.results[0]?.point) === p);
        if (!matches.length) return '';
        const failures = matches.some(x => x.results.some(obs => obs.status === 'FAILED'));
        const allPassed = matches.every(x => x.results.length && x.results.every(obs => obs.status === 'PASSED'));
        const tone = failures ? 'FAILED' : allPassed ? 'PASSED' : '';
        const hint = p + ' · ' + matches.length + (tone ? ' · ' + tone : '');
        return `<i class="dot" data-status="${tone}" title="${hint}">${abbr}</i>`;
    }).join('');
}
function issueButtons(c) {
    if (!c.issues.length) return '';
    const open = view.issues.has(cards.indexOf(c));
    const label = c.issues.some(x=>x.ci === null) ? 'Issues' : 'Failed checks';
    return `<div class="issues">
        <button class="issues-toggle" aria-expanded="${open}">${icon(open?'down':'next')}${label}<b>${c.issues.length}</b></button>
        ${open ? c.issues.map(({ri,ci,check,obs}) => {
            const row = c.rows[ri];
            return `<button class="issue" data-row="${ri}" data-check="${ci ?? ''}">
                <span>${cut(row.title)}${obs?.attempt != null ? ' · attempt '+esc(obs.attempt) : ''}${icon('arrow')}</span>
                ${check ? `<b>${esc(check.title)}</b>${kv('Expected',check.expected)}${kv('Actual',obs.actual)}` :
                    kv(row.raw.status,row.raw.reason || 'No detail exported')}
            </button>`;
        }).join('') : ''}
    </div>`;
}
function nodeCard(c,i) {
    const active = view.node === i, opened = view.opened.has(i);
    const checkpoints = c.rows.flatMap(r => r.checks);
    const st = c.domain?.status;
    const split = st && c.result.status!==st;
    const scope = split ? projections[view.mode]+' · '+st : undefined;
    const g = !view.record && entryFor(view.key)?.grid;
    const label = doc().kind === 'flow' ? c.call.scenario : g ? [g.level,g.module].filter(Boolean).join('  |  ') : 'Scenario';
    const rows = !opened ? '' : c.rows.map((r,ri) =>
        `<button class="step" data-row="${ri}" data-step="${esc(r.id)}" aria-pressed="${active && view.step===ri}">
            ${r.raw ? badge(r.raw.status,'') : ''}${cut(r.title)}
            <span class="dots">${dots(r.checks)}</span>
        </button>`).join('');
    return `<article class="node" data-id="${esc(c.call.id)}" data-node="${i}" data-status="${esc(st)}" aria-current="${active}">
        <div class="overview dots">${dots(checkpoints)}</div>
        <button class="node-title">
            <span>${cut(c.call.id)}${badge(st,scope)}</span>
            <span>${icon('grid')}${cut(label)}</span>
            ${split ? `<span>Scenario overall${badge(c.result.status,c.result.status)}</span>` : ''}
        </button>
        <div class="users">${icon('user')} Users ${cut(c.users.join(', ') || 'anonymous')}</div>
        <button class="steps-toggle" aria-expanded="${opened}">${icon(opened?'down':'next')}
          ${view.mode==='contract' && c.domain?'Results':'Steps'}<span>${String(c.rows.length).padStart(2,'0')}</span>
        </button>
        ${rows ? '<div class="steps">'+rows+'</div>' : ''}${issueButtons(c)}
    </article>`;
}
function canvas() {
    const issues = cards.filter(c=>c.issues.length);
    const open = issues.every(c=>view.issues.has(cards.indexOf(c)));
    const steps = cards.every((_,i)=>view.opened.has(i));
    $('issues-all').hidden = !issues.length;
    $('issues-all').innerHTML = icon(open?'collapse':'expand')+(open?'Collapse':'Expand')+' issues · '+issues.reduce((n,c)=>n+c.issues.length,0);
    $('issues-all').setAttribute('aria-expanded',String(open));
    $('steps-all').hidden = !cards.length;
    $('steps-all').innerHTML = icon(steps?'collapse':'expand')+(steps?'Collapse steps':'Expand steps');
    $('steps-all').setAttribute('aria-expanded',String(steps));
    const rpt = doc()?.report;
    const shown = rpt && reportModes(doc()).includes(view.mode);
    const title = draft ? 'Replay' : shown ? 'Run' : 'Declaration';
    $('context').innerHTML = !view ? '' : `<span>${icon(draft?'history':view.kind)}${title}</span>` +
        (shown ? `<span id="result" data-status="${esc(rpt.status)}">${badge(rpt.status,'Overall · '+rpt.status)}</span>` : '') +
        (view.record && !shown ? '<span>Not selected for this run</span>' : '');
    $('trail').innerHTML = cards.length ? icon(view.kind) + esc(cards.length + (cards.length===1?' scenario':' scenarios') +
        '  ·  ' + cards.reduce((n,c)=>n+c.rows.length,0) + (view.mode==='contract' && shown?' results':' steps')) : '';
    $('line').innerHTML = cards.length ? cards.map(nodeCard).join('<div class="wire"></div>') :
        `<div class="empty">${esc(view?.error || 'No declarations in this project')}</div>`;
    layout();
}
const viewport = $('viewport'), line = $('line');
function layout() {
    const w = viewport.clientWidth, h = viewport.clientHeight;
    if (!w || !h) return;
    const width = line.offsetWidth, height = line.offsetHeight;
    const fit = Math.min(1,Math.max(1,w-38)/Math.max(1,width),Math.max(1,h-70)/Math.max(1,height));
    // Prefer readable steps on large plans until the user explicitly requests Fit.
    zoom = manualZoom === 'fit' ? fit : manualZoom ?? Math.max(.78,fit);
    const sw = Math.max(w,Math.ceil(width*zoom)+36);
    const sh = Math.max(h,Math.ceil(height*zoom)+70);
    Object.assign($('surface').style,{width:sw+'px',height:sh+'px'});
    Object.assign(line.style,{transform:'scale('+zoom+')',left:(sw-width*zoom)/2+'px',top:(sh-height*zoom)/2+12+'px'});
    $('scale').textContent = Math.round(zoom*100)+'%';
    $('fit').setAttribute('aria-pressed',String(zoom===fit));
}
function revealSelection() {
    const chosen = line.querySelector('.step[aria-pressed=true]') || line.querySelector('.node[aria-current=true]');
    if (!chosen) return;
    const v = viewport.getBoundingClientRect(), c = chosen.getBoundingClientRect();
    if (c.right>v.right || c.left<v.left) viewport.scrollLeft += (c.left+c.right-v.left-v.right)/2;
    if (c.top<v.top+24 || c.bottom>v.bottom) viewport.scrollTop += (c.top+c.bottom-v.top-v.bottom)/2;
}
function checkPanel(c,r,check,i) {
    const open = view.checks.has(i);
    const point = check.loc?.point || check.results[0]?.point;
    const result = check.results.length===1 ? badge(check.results[0].status) :
        check.results.length ? '<small>'+check.results.length+' results</small>' : '';
    const slots = check.results.map(obs => {
        const heading = obs.attempt != null ? 'Attempt ['+obs.attempt+']' : 'Observation';
        const linked = obs.grouped ? obs.links.map(l => kv(l.step_id,l.check+' ['+l.index+']')).join('') : '';
        return `${obs.attempt!=null || check.results.length>1 ? '<h4>'+esc(heading)+badge(obs.status)+'</h4>':''}
            ${obs.grouped ? kv('Scope','Group only')+linked : kv('Actual',obs.actual)}`;
    }).join('');
    const noData = !r.raw ? (view.record ? 'No result' : 'Not run') :
        view.mode === 'contract' ? 'No individual verdict' : 'No observation';
    return `<div class="check">
        <button class="check-toggle" data-ci="${i}" aria-expanded="${open}">
            ${icon(open?'down':'next')}<i class="dot">${esc(points[point] || '·')}</i>${cut(check.title)}${result}
        </button>
        ${!open ? '' : `<div class="check-body">
            ${check.loc ? kv('Source',check.loc.step_id+' · '+point+' ['+check.loc.index+']') : ''}
            ${kv('Expected',check.expected)}
            ${slots || kv('Actual',noData)}
        </div>`}
    </div>`;
}
function group(label,html) {
    return html ? `<section class="group"><h3>${esc(label)}</h3>${html}</section>` : '';
}
function mappings(obj,format) {
    return Object.entries(obj || {}).map(([k,v])=>kv(k,format(v,k))).join('');
}
function actionInfo(step,plan) {
    if (!step) return '';
    const req = step.do.request || step.expect?.request;
    let html = kv('Action',typeof step.do === 'string' ? step.do : 'request');
    for (const k of ['target','key','duration','object_id','value','poll','object_poll']) {
        if (k in step) html += kv(k,typeof step[k]==='object' ? value(step[k],plan):step[k]);
    }
    if (req) {
        html += kv('Request',requestText(req,plan));
        for (const k of ['query','body']) if (k in req) html += kv(k,value(req[k],plan));
        if (req.headers_declared) html += kv('Headers','Not exported');
        if (req.files) html += kv('Files',req.files.map(file=>file.sha256).join('\n'));
    }
    if (step.file) html += kv('File',step.file.sha256);
    return html + kv('On failure',step.on_failure);
}
function notes(row) {
    return [['Skipped',row?.skipped],['Not checked',row?.not_checked],
        ['After failure',row?.after_failures || row?.flow_after_failures]]
        .map(([label,entries])=>entries?.length?kv(label,entries.join(', ')):'').join('');
}
function inspectStep(c,r) {
    const st = r.raw, step = r.step;
    const block = (st?.blocked_by || []).map(id =>
        `<button class="blocker" data-blocker="${esc(id)}">Blocked by ${cut(id)} ${icon('arrow')}</button>`).join('');
    const meta = `<section class="group">
        ${button('parent',icon('back')+cut(c.call.id))}
        <h2>${cut(r.title)}${badge(st?.status)}</h2>
        ${step ? kv('User',step.user)+kv('Session',step.session) : ''}
        ${st?.session_generation != null ? kv('Generation',st.session_generation) : ''}
        ${st?.attempts > 1 ? kv('Attempts',st.attempts) : ''}
        ${st?.reason ? kv('Reason',st.reason) : ''}${block}${notes(st)}
        ${st?.object_poll ? kv('Object poll',JSON.stringify(st.object_poll)):''}
    </section>`;
    const actions = group('Operation',actionInfo(step,c.plan));
    const source = step?.source;
    const origin = source ? group('Source',kv('Scenario',source.scenario_id) +
        kv('Step',source.step_id) + (source.include_step_id ? kv('Include',source.include_step_id) : '') +
        (source.source_user && source.source_user!==source.effective_user ?
            kv('User mapping',source.source_user+' → '+source.effective_user) : '') +
        kv('SHA-256',source.sha256)) : '';
    const checks = `<section class="group"><h3>Checks <small>${r.checks.length}</small>
        ${r.checks.length ? button('open-checks','Expand all')+button('close-checks','Collapse all') : ''}</h3>
        ${r.checks.map((ch,i)=>checkPanel(c,r,ch,i)).join('') || '<p>No checks in this projection</p>'}</section>`;
    const extras = (st?.local?.bindings || []).map(b => kv(b.from_step+'.'+b.response_field,JSON.stringify(b.value))).join('') +
        (st?.local?.observations || []).map(o=>kv(o.object+' #'+o.observation_index,JSON.stringify(o))).join('');
    return meta + (st ? checks+actions : actions+checks) + group('Local evidence',extras) + origin;
}
function inspectNode(c) {
    const d = doc().declaration;
    const intro = `<section class="group"><h2>${cut(c.call.id)}</h2>
        ${c.domain ? kv(projections[view.mode],c.domain.status)+kv('Scenario overall',c.result.status) : ''}
        ${kv('Scenario',c.call.scenario)}${kv('Users',c.users.join(', ') || 'anonymous')}
        ${d.flow ? kv('Flow',d.flow)+kv('On failure',d.on_failure) : ''}
        ${notes(c.domain)}</section>`;
    const steps = c.rows.map((row,i) => `<button class="row-link" data-row="${i}">${cut(row.title)}
        ${row.raw ? badge(row.raw.status) : '<small>'+esc(row.action)+'</small>'}${icon('next')}</button>`).join('');
    const params = Object.entries(c.plan.parameters).map(([key,v])=>{
        const source = c.plan.parameter_origins[key];
        if (d.flow && source?.flow_node_id !== c.call.id) return '';
        const name = [source?.include_step_id,source?.name || key].filter(Boolean).join('.');
        return kv(name,value(v,c.plan));
    }).join('');
    const ref = v=>value({kind:'reference',...v},c.plan);
    const write = mappings(c.call.write_flow,ref);
    const aliases = d.flow ? '' : mappings(d.results,ref) +
        Object.entries(d.included_results).map(([call,results]) =>
            Object.entries(results).map(([k,v])=>kv(call+'.'+k,ref(v))).join('')).join('');
    const known = doc().report?.local_parameters?.[view.mode];
    return intro + group('Steps',steps) + group('Parameters',params) +
        group('Write to Flow',write) + group('Named results',aliases) +
        group('Local parameters',mappings(known,v=>JSON.stringify(v))) +
        group('Source',kv('File',view.key) + (d.flow ? kv('Flow SHA-256',d.sha256) +
            kv('Scenario SHA-256',d.dependencies[c.call.scenario]?.sha256) : kv('SHA-256',d.sha256)));
}
function inspect(keepScroll=false) {
    const pane = $('inspector'), old = pane.scrollTop, c = current(), r = c?.rows[view.step];
    $('heading').innerHTML = icon(r?'scenario':'grid')+(r?'Step details':'Scenario')+'<small>'+esc(projections[view?.mode])+'</small>';
    pane.innerHTML = !c ? '<p>'+esc(view?.error || 'Select a declaration')+'</p>' : r ? inspectStep(c,r) : inspectNode(c);
    pane.scrollTop = keepScroll ? old : 0;
}


function renderRows(reset=false) {
    const area=$('rows'), prior=area.scrollTop;
    $('last').innerHTML=busy?'Working…': view?.record && reportModes(doc()).includes(view.mode)
        ? cut(time(view.record)+' · '+view.record.target) : '';
    $('history').setAttribute('aria-pressed',String(tab==='history'));
    $('run-log').setAttribute('aria-pressed',String(tab==='run-log'));
    $('collapse').innerHTML=icon(body.classList.contains('no-log')?'expand':'down');
    if (tab==='history') {
        const choices=Object.entries(projections).map(([k,v])=>`<option value="${k}" ${k===projectionFilter?'selected':''}>${v}</option>`);
        area.innerHTML=`<div class="filters"><input id="filter" type="search" aria-label="Find runs" placeholder="Filter runs" value="${esc(filter)}">
            <select id="filter-mode" aria-label="Filter projection"><option value="">All projections</option>${choices.join('')}</select></div>
            <div id="records"></div>`;
        populateHistory();
    } else {
        const rows=cards.flatMap((c,n)=>c.rows.map((r,i)=> {
            const st=r.raw;
            if (!st) return '';
            return `<button class="trace" data-row="${i}" data-node="${n}" data-step="${esc(r.id)}"
                data-status="${esc(st.status)}" aria-current="${view.node===n && view.step===i}">
                ${badge(st.status)}${cut(c.call.id)}${cut(r.title)}
                ${cut(st.reason || st.skipped[0] || st.not_checked[0] || (st.attempts>1?st.attempts+' attempts':''))}
                <span class="dots">${dots(r.checks)}</span>
            </button>`;
        })).join('');
        const empty=busy ? 'Working…' : doc()?.report ? 'No step results for this projection.' :
            view?.error || 'No run selected. Choose a target with Run or open History.';
        area.innerHTML=rows || '<div class="empty">'+esc(empty)+'</div>';
    }
    area.scrollTop=reset?0:prior;
}
function populateHistory() {
    const matches=history.filter(x=> (!projectionFilter || x.projection===projectionFilter ||
        projectionFilter==='backend' && x.projection==='contract') &&
        [x.name,x.target,x.status,x.key,x.id].some(s=>s.toLowerCase().includes(filter.toLowerCase())));
    $('records').innerHTML=matches.map(x=>
        `<button class="record" data-record="${esc(x.id)}" aria-current="${x.id===view?.record?.id}" data-status="${esc(x.status)}"
            title="${esc(x.key+' · '+x.id)}">
            ${cut(time(x))}<span>${cut(x.name)}<small>${esc(x.target)}${local(x)?' · Full local':''}</small></span>
            ${cut(x.projection==='contract' ? 'Backend + Contract' : projections[x.projection])}
            ${cut(x.elapsed_ms+' ms')}${badge(x.status)}
        </button>`).join('') || '<div class="empty">No saved runs match this view.</div>';
}
function render(reset=false) {
    header();
    navigatorTree();
    canvas();
    inspect();
    renderRows(reset);
    if (reset) revealSelection();
}
function chooseNode(n, row=null, check=null) {
    if (!cards[n]) return;
    const c=cards[n];
    if (row!==null && !c.rows[row]) return;
    view.node=n;
    view.step=row;
    view.checks.clear();
    if (row!==null) {
        view.opened.add(n);
        const focus=check ?? c.issues.find(x=>x.ri===row)?.ci ?? 0;
        view.checks.add(focus);
    }
    body.classList.remove('no-right');
    if (isNarrow()) body.classList.add('no-left');
    render();
    revealSelection();
    $('inspector').querySelector('.check-body')?.scrollIntoView({block:'nearest'});
    $('rows').querySelector('.trace[aria-current=true]')?.scrollIntoView({block:'nearest'});
}
function setProjection(mode) {
    if (!view || view.mode===mode || busy) return;
    if (draft && !reportModes(doc()).includes(mode)) return;
    view.mode=mode;
    const at=view.node;
    firstSelection();
    if (!cards.some(c=>c.issues.length)) view.node=at;
    render(true);
}
function proposeRun() {
    if (busy || draft || !targets().length || !doc()) return;
    $('run-title').textContent = 'Run '+projections[view.mode];
    $('run-name').textContent=view.name;
    $('target').innerHTML=targets().map(t=>`<option value="${esc(t.id)}">${esc(t.label)}</option>`).join('');
    $('consequence').textContent={
        backend:'Backend sends the declared requests. This can change target data.',
        contract:'Backend will run once and can change target data. Contract then compares those recordings.',
        frontend:'Frontend uses the configured mock responses in a browser.',
        e2e:'E2E runs against the configured target and can change its data.'
    }[view.mode];
    $('full-local').checked=false;
    $('confirm').showModal();
}
function applyRecord({document,record},replay) {
    if (document.export_version!==1 || (document.profile==='full-local')!==local(record))
        throw Error('Incompatible report.');
    const prior=view;
    view={...record,mode:record.projection,document,record,opened:new Set(),issues:new Set(),checks:new Set()};
    // Historical declarations and results travel together. Never join to today's files.
    if (!replay) view.scopes=prior.scopes;
    try {firstSelection();}
    catch {view=prior;rebuild();throw Error('Incompatible report.');}
    if (replay && !draft) draft={view:prior,zoom:manualZoom,x:viewport.scrollLeft,y:viewport.scrollTop};
    if (replay) manualZoom=null;
    if (!replay) {
        history.unshift(record);
        tab='run-log';
        body.classList.remove('no-log');
    }
}
async function command(name,payload) {
    if (busy) return;
    $('notice').hidden=true;
    busy=true;
    header();
    if (name==='run') {
        const item=entryFor(view.key);
        view=initialize(item,view.mode);
        firstSelection();
        tab='run-log';
        render(true);
    }
    try {
        const response=await api(name,payload);
        applyRecord(response,name==='open');
    } catch(e) {
        notice(e);
    } finally {
        busy=false;
        render(name==='run');
        revealSelection();
    }
}
function openHistory(id) {
    const record=history.find(x=>x.id===id);
    if (!record || busy) return;
    if (local(record)) {
        $('reveal').onclick=()=>{
            $('consent').close();
            command('open',{id,full_local:true});
        };
        $('consent').showModal();
    } else command('open',{id,full_local:false});
}
function back() {
    if (!draft || busy) return;
    view=draft.view;
    manualZoom=draft.zoom;
    const {x,y}=draft;
    draft=null;
    rebuild();
    render();
    viewport.scrollTo(x,y);
}
function openTab(name) {
    tab=name;
    body.classList.remove('no-log','focus');
    renderRows(true);
    layout();
    revealSelection();
    if (name==='history') refreshHistory();
}
let refreshSerial=0;
async function refreshHistory() {
    const serial=++refreshSerial;
    try {
        const result=await api('history');
        if (serial!==refreshSerial || busy) return;
        history=result.records;
        if ($('records')) populateHistory();
    } catch(e) {
        if (serial!==refreshSerial) return;
        history=[];
        if ($('records')) populateHistory();
        notice(e);
    }
}

$('catalog').onclick=e=>{
    const b=e.target.closest('button');
    if (!b || busy) return;
    if (b.dataset.act || b.dataset.fold != null) {
        if (b.dataset.act) folded = new Set(b.dataset.act==='collapse'?catalog.map(x=>x.key):[]);
        else {
            const key=catalog[+b.dataset.fold].key;
            folded.has(key)?folded.delete(key):folded.add(key);
        }
        navigatorTree();
        return;
    }
    const item=catalog[+b.dataset.item];
    if (item.key!==view?.key || (draft && b.dataset.node==null)) showItem(item,view?.mode);
    if (b.dataset.node!=null) chooseNode(+b.dataset.node);
};
$('modes').onclick=e=>{
    const p=e.target.closest('button')?.dataset.projection;
    if (p) setProjection(p);
};
$('line').onclick=e=>{
    const b=e.target.closest('button'), node=e.target.closest('.node');
    if (!node || dragMoved || hand) return;
    const n=+node.dataset.node;
    if (b?.matches('.steps-toggle,.issues-toggle')) {
        const set=b.matches('.steps-toggle')?view.opened:view.issues;
        set.has(n)?set.delete(n):set.add(n);
        canvas();
    } else if (b?.dataset.row != null) chooseNode(n,+b.dataset.row,b.dataset.check?+b.dataset.check:null);
    else chooseNode(n);
};
$('inspector').onclick=e=>{
    const b=e.target.closest('button');
    if (!b || !view) return;
    const {act,ci,row,blocker}=b.dataset;
    if (act==='parent') return chooseNode(view.node);
    if (row!=null) return chooseNode(view.node,+row);
    if (blocker) {
        for (const [i,c] of cards.entries()) {
            // A Contract verdict may cover several declared source steps.
            const at=c.rows.findIndex(r=>r.id===blocker ||
                r.raw?.declared_checks.some(check=>check.step_id===blocker));
            if (at>=0) return chooseNode(i,at);
        }
        const node=cards.findIndex(c=>c.call.id===blocker || c.call.step_ids.includes(blocker));
        if (node>=0) return chooseNode(node);
        notice(Error('Blocking step unavailable in this projection.'));
        return;
    }
    if (ci!=null) view.checks.has(+ci)?view.checks.delete(+ci):view.checks.add(+ci);
    else if (act==='open-checks') view.checks=new Set(current().rows[view.step].checks.keys());
    else if (act==='close-checks') view.checks.clear();
    inspect(true);
};
$('rows').onclick=e=>{
    const b=e.target.closest('button');
    if (b?.dataset.record) openHistory(b.dataset.record);
    else if (b?.dataset.node!=null) chooseNode(+b.dataset.node,+b.dataset.row);
};
$('rows').oninput=e=>{
    if (e.target.id==='filter') filter=e.target.value;
    if (e.target.id==='filter-mode') projectionFilter=e.target.value;
    populateHistory();
};
$('start').onclick=()=>{
    $('confirm').close();
    if (busy || draft) return;
    const full_local=$('full-local').checked;
    $('full-local').checked=false;
    refreshSerial++;
    command('run',{key:view.key,revision:entryFor(view.key).revision,target:$('target').value,
        projection:view.mode,full_local});
};
for (const b of document.querySelectorAll('[data-close]')) b.onclick=()=>b.closest('dialog').close();
$('steps-all').onclick=()=>{
    view.opened=cards.every((_,i)=>view.opened.has(i))?new Set():new Set(cards.keys());
    canvas();
};
$('issues-all').onclick=()=>{
    view.issues=cards.every((c,i)=>!c.issues.length || view.issues.has(i))?new Set():new Set(cards.keys());
    canvas();
};
$('search').oninput=navigatorTree;
$('notice').onclick=()=>$('notice').hidden=true;
$('run').onclick=proposeRun;
$('refresh').onclick=reload;
$('back').onclick=back;
$('history').onclick=()=>openTab('history');
$('run-log').onclick=()=>openTab('run-log');

let hand=false, dragMoved=false;
function setHand(on) {
    hand=on;
    viewport.classList.toggle('hand',on);
    $('pointer').setAttribute('aria-pressed',String(!on));
    $('hand').setAttribute('aria-pressed',String(on));
}
function setZoom(newZoom) {
    const x=viewport.scrollLeft+viewport.clientWidth/2, y=viewport.scrollTop+viewport.clientHeight/2;
    const relX=(x-line.offsetLeft)/zoom, relY=(y-line.offsetTop)/zoom;
    manualZoom=newZoom===null?'fit':Math.max(.05,Math.min(1.7,newZoom));
    layout();
    viewport.scrollLeft=line.offsetLeft+relX*zoom-viewport.clientWidth/2;
    viewport.scrollTop=line.offsetTop+relY*zoom-viewport.clientHeight/2;
    if (newZoom===null) revealSelection();
}
function panel(side) {
    if (side!=='focus') body.classList.remove('focus');
    body.classList.toggle(side==='focus'?'focus':'no-'+side);
    if(isNarrow() && side==='left') body.classList.add('no-right');
    if(isNarrow() && side==='right') body.classList.add('no-left');
    header();
    layout();
    revealSelection();
    renderRows();
}
function resize(side, delta, start) {
    const max=side==='bottom'?window.innerHeight*.55:window.innerWidth*.42;
    const min=side==='bottom'?115:side==='left'?185:274;
    const size=Math.max(min,Math.min(max,start+(side==='left'?delta:-delta)));
    if(side==='bottom') body.classList.remove('no-log');
    css.setProperty('--'+side,size+'px');
}
body.addEventListener('pointerdown',e=>{
    const sash=e.target.closest('.sash');
    dragMoved=false;
    if (e.button !== 0 || (!sash && (!viewport.contains(e.target) || (!hand && e.target.closest('.node'))))) return;
    const target=sash || viewport, side=sash?.dataset.resize;
    if (sash || hand) e.preventDefault();
    const left=viewport.scrollLeft, top=viewport.scrollTop;
    const initial=side==='bottom'?sash.parentNode.offsetHeight:sash?.parentNode.offsetWidth;
    target.setPointerCapture(e.pointerId);
    target.onpointermove=m=>{
        const dx=m.clientX-e.clientX,dy=m.clientY-e.clientY;
        if (Math.abs(dx)+Math.abs(dy)>3) dragMoved=true;
        if (side) resize(side,side==='bottom'?dy:dx,initial);
        else viewport.scrollTo(left-dx,top-dy);
    };
    target.onlostpointercapture=()=>{target.onpointermove=null;};
});
document.addEventListener('keydown',e=>{
    if (e.target.matches('input,select') || document.querySelector('dialog[open]')) return;
    if (e.target.matches('.sash') && e.key.startsWith('Arrow')) {
        e.preventDefault();
        const side=e.target.dataset.resize, parent=e.target.parentNode;
        resize(side,['ArrowLeft','ArrowUp'].includes(e.key)?-18:18,side==='bottom'?parent.offsetHeight:parent.offsetWidth);
        return;
    }
    if (e.key==='Escape') {
        if (body.classList.contains('focus')) panel('focus');
        else if (hand) setHand(false);
        else if (view?.step!=null) chooseNode(view.node);
        else if (draft) back();
    }
    if (e.metaKey||e.ctrlKey||e.altKey) return;
    if (e.key==='0') setZoom(null);
    if (e.key==='f') panel('focus');
});
$('pointer').onclick=()=>setHand(false);
$('hand').onclick=()=>setHand(true);
$('plus').onclick=()=>setZoom(zoom+.1);
$('minus').onclick=()=>setZoom(zoom-.1);
$('scale').onclick=()=>setZoom(1);
$('fit').onclick=()=>setZoom(null);
$('hide').onclick=()=>panel('right');
$('project').onclick=()=>panel('left');
$('collapse').onclick=()=>panel('log');
$('theme').onclick=()=>{
    const html=document.documentElement;
    html.dataset.theme=html.dataset.theme==='dark'?'light':'dark';
    header();
};
for (const side of ['left','right','focus']) $(side).onclick=()=>panel(side);
for (const k of ['pointer','hand','minus','plus','fit','focus','left','right','hide','refresh']) $(k).innerHTML=icon(k==='hide'?'close':k);
for (const [k,ic] of [['back','back'],['history','history'],['run-log','log']]) $(k).insertAdjacentHTML('afterbegin',icon(ic));
if (isNarrow()) body.classList.add('no-right','no-left');
smallWindow.addEventListener('change',()=>{
    if (isNarrow()) body.classList.add('no-right','no-left');
    else body.classList.remove('no-right','no-left');
    header();
});
new ResizeObserver(layout).observe(viewport);
setHand(false);
reload();
