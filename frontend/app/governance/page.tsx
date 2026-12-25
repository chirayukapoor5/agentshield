'use client';

import Link from 'next/link';
import { FormEvent, ReactNode, useEffect, useState } from 'react';
import css from './pilot.module.css';

const origin = process.env.NEXT_PUBLIC_API_URL ?? 'http://127.0.0.1:8000';
const root = '/api/v2/governance';
const sections = ['Overview', 'Agents', 'Policies', 'Approval inbox', 'Analytics', 'Audit history', 'Experiments', 'System health'] as const;
type Section = typeof sections[number];
type Row = Record<string, unknown>;
type User = { organization: string; organization_id: number; role: string; actor: string };
type Agent = { id: string; label: string; owner: string; tools: string[]; active: boolean; expires_at: string };
type Action = {
  id: string; tool: string; agent_id: string; arguments: Row; context: Row | null; workflow_id: string;
  state: string; risk: string; reason: string; rule_id: string; policy_version: number;
  expires_at: string; escalated_at: string | null; reviewer: string | null; reviewed_at: string | null; review_reason: string | null;
};
const initialFilters = { start: '', end: '', agent: '', workflow: '', risk: '', version: '' };
const tools = ['list_ci_runs', 'get_ci_run', 'get_test_summary', 'create_incident'];
const words = (value: string) => value.replaceAll('_', ' ');
const str = (v: unknown) => v == null ? 'N/A' : String(v);
const when = (v: unknown) => typeof v === 'string' ? new Date(v).toLocaleString() : 'N/A';
const seconds = (v: unknown) => typeof v === 'number' ? v.toFixed(2) + ' s' : 'N/A';
const rate = (v: unknown) => {
  const x = v as { value: number | null; numerator: number; denominator: number } | undefined;
  return x && x.value !== null ? `${(100 * x.value).toFixed(1)}% (${x.numerator}/${x.denominator})` : 'N/A';
};
const money = (v: number) => new Intl.NumberFormat('en-US', {style: 'currency', currency: 'USD'}).format(v);

async function fetchData<T>(path: string, token: string, init?: RequestInit): Promise<T> {
  const result = await fetch(origin + path, {...init, cache: 'no-store', headers: {
    ...(token ? {Authorization: 'Bearer ' + token} : {}), ...init?.headers,
  }});
  const data = await result.json();
  if (!result.ok) throw new Error(typeof data.detail === 'string' ? words(data.detail) : 'Request failed');
  return data;
}

function Panel({title, children}: {title: string; children: ReactNode}) {
  return <section className={css.panel}><h2>{title}</h2>{children}</section>;
}
function Pairs({items}: {items: [string, ReactNode][]}) {
  return <dl className={css.pairs}>{items.map(([key, value]) => <div key={key}><dt>{key}</dt><dd>{value}</dd></div>)}</dl>;
}
function Table({head, children}: {head: string[]; children: ReactNode}) {
  return <div className={css.table}><table><thead><tr>{head.map(item => <th key={item}>{item}</th>)}</tr></thead><tbody>{children}</tbody></table></div>;
}

export default function Pilot() {
  const [user, setUser] = useState<User | null>(null);
  const [token, setToken] = useState('');
  const [section, setSection] = useState<Section>('Overview');
  const [agents, setAgents] = useState<Agent[]>([]);
  const [policies, setPolicies] = useState<Row[]>([]);
  const [approvals, setApprovals] = useState<Action[]>([]);
  const [metrics, setMetrics] = useState<Row>({});
  const [events, setEvents] = useState<Row[]>([]);
  const [experiment, setExperiment] = useState<Row>({});
  const [health, setHealth] = useState<Row>({});
  const [tickets, setTickets] = useState<Row[]>([]);
  const [filters, setFilters] = useState(initialFilters);
  const [applied, setApplied] = useState(initialFilters);
  const [history, setHistory] = useState(false);
  const [draft, setDraft] = useState('');
  const [issued, setIssued] = useState('');
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);
  const [revision, setRevision] = useState(0);
  const [assumptions, setAssumptions] = useState({requests: 1000, percent: 30, minutes: 2, hourly: 60});
  const [hourly, setHourly] = useState(60);

  const admin = user?.role === 'admin';
  const reviewer = admin || user?.role === 'reviewer';
  const refresh = () => setRevision(value => value + 1);

  useEffect(() => {
    if (!user || !token) return;
    let active = true;
    const query = new URLSearchParams({organization: String(user.organization_id)});
    for (const [key, value] of Object.entries(applied)) {
      if (value) query.set(key, key === 'start' || key === 'end' ? new Date(value).toISOString() : value);
    }
    const load = <T,>(path: string, setter: (value: T) => void) =>
      fetchData<T>(root + path, token).then(value => { if (active) setter(value); });
    setBusy(true); setError('');
    const jobs: Promise<void>[] = [load('/agents', setAgents)];
    if (section === 'Overview' || section === 'Analytics') jobs.push(load('/analytics?' + query + '&hourly_cost=' + hourly, setMetrics));
    if (section === 'Overview' || section === 'System health') jobs.push(load('/health', setHealth));
    if (section === 'Overview') jobs.push(load('/tickets', setTickets));
    if (section === 'Policies') jobs.push(load('/policies', setPolicies));
    if (section === 'Approval inbox') jobs.push(load('/approvals?' + query + '&state=' + (history ? 'all' : 'pending'), setApprovals));
    if (section === 'Audit history') jobs.push(load('/events?' + query, setEvents));
    if (section === 'Experiments') jobs.push(load('/experiments', setExperiment));
    Promise.all(jobs).catch(e => { if (active) setError(e.message); }).finally(() => { if (active) setBusy(false); });
    return () => {active = false;};
  }, [user, token, section, applied, revision, hourly, history]);

  async function login(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setError(''); setBusy(true);
    try {
      const session = await fetchData<{access_token: string}>('/api/v1/auth/login', '', {
        method: 'POST', body: new URLSearchParams({username: str(form.get('email')), password: str(form.get('password'))}),
      });
      const me = await fetchData<User>(root + '/me', session.access_token);
      setUser(me); setToken(session.access_token);
    } catch (e) {setError((e as Error).message);}
    finally {setBusy(false);}
  }

  async function mutate<T>(path: string, body: unknown, notice: string, done?: (result: T) => void) {
    setError(''); setMessage(''); setBusy(true);
    try {
      const result = await fetchData<T>(root + path, token, {method: 'POST', ...(body === undefined ? {} : {
        body: JSON.stringify(body), headers: {'Content-Type': 'application/json'},
      })});
      done?.(result); setMessage(notice); refresh();
    } catch (e) {setError((e as Error).message);}
    finally {setBusy(false);}
  }

  const workload = assumptions.requests * assumptions.percent / 100;
  const hours = workload * assumptions.minutes / 60;
  const cost = Number(metrics.estimated_labor_cost);

  return <main className={css.shell}>
    <header className={css.top}><div><b className={css.mark}>A</b><strong>AgentShield</strong><small>Governance</small></div>
      <div><Link href="/">Legacy scanner</Link>{user && <button className={css.secondary} onClick={() => window.location.reload()}>Sign out</button>}</div></header>
    {!user ? <section className={css.login}><p className={css.eyebrow}>Enterprise pilot</p><h1>Agent governance</h1>
      <p>Sign in with a provisioned account to manage policies, review proposed actions, and inspect execution evidence.</p>
      <form onSubmit={login}><label>Email<input name="email" type="email" required autoComplete="username" /></label>
        <label>Password<input name="password" type="password" required autoComplete="current-password" /></label>
        <button disabled={busy}>{busy ? 'Signing in…' : 'Sign in'}</button></form>
      {error && <p className={css.error} role="alert">{error}</p>}</section> :
    <div className={css.layout}>
      <aside className={css.sidebar}><div className={css.account}><strong>{user.organization}</strong><span>{user.role}</span></div>
        <nav aria-label="Governance sections">{sections.map(item => <button key={item} aria-current={section === item ? 'page' : undefined}
          onClick={() => {setMessage(''); setIssued(''); setSection(item);}}>{item}</button>)}</nav>
        <p>Local sandbox</p></aside>
      <div className={css.content}>
        <div className={css.title}><div><p className={css.eyebrow}>{user.organization}</p><h1>{section === 'Overview' ? 'Governance overview' : section === 'Analytics' ? 'Approval intelligence' : section}</h1></div>
          <button className={css.secondary} onClick={refresh}>Refresh</button></div>
        <div className={css.banner}><b>Synthetic demonstration</b> CI data and tickets are fictional. Activity is captured from the running gateway.</div>
        {(['Overview','Approval inbox','Analytics','Audit history'] as Section[]).includes(section) &&
          <form className={css.filters} onSubmit={e => {e.preventDefault(); setApplied({...filters});}}>
            <label>Organization<select disabled value={user.organization_id}><option value={user.organization_id}>{user.organization}</option></select></label>
            <label>Agent<select value={filters.agent} onChange={e => setFilters({...filters, agent: e.target.value})}><option value="">All agents</option>{agents.map(agent => <option key={agent.id} value={agent.id}>{agent.label}</option>)}</select></label>
            <label>Workflow ID<input value={filters.workflow} onChange={e => setFilters({...filters, workflow:e.target.value})} placeholder="All workflows" /></label>
            <label>Risk<select value={filters.risk} onChange={e => setFilters({...filters, risk:e.target.value})}><option value="">All categories</option><option>low</option><option>review</option><option>prohibited</option></select></label>
            <label>Policy version<input type="number" min="1" value={filters.version} onChange={e => setFilters({...filters, version:e.target.value})} placeholder="All versions" /></label>
            <label>From<input type="datetime-local" value={filters.start} onChange={e => setFilters({...filters, start:e.target.value})} /></label>
            <label>Before<input type="datetime-local" value={filters.end} onChange={e => setFilters({...filters, end:e.target.value})} /></label>
            <button className={css.secondary}>Apply filters</button><button type="button" className={css.secondary} onClick={() => {setFilters(initialFilters); setApplied(initialFilters);}}>Clear</button>
          </form>}
        {error && <p className={css.error} role="alert">{error}</p>}{message && <p className={css.banner} role="status">{message}</p>}
        {busy && <p className={css.muted} role="status">Loading gateway data…</p>}

        {section === 'Overview' && <>
          <div className={css.cards}>{[['Agent requests', metrics.requests], ['Pending reviews', metrics.pending_in_cohort], ['Successful executions', metrics.execution_successes], ['Policy denials', metrics.blocked_requests]].map(([label, value]) =>
            <div className={css.card} key={str(label)}><span>{str(label)}</span><strong>{str(value)}</strong></div>)}</div>
          <div className={css.two}><Panel title="Approval and execution"><Pairs items={[
            ['Unchanged approvals',rate(metrics.unchanged_approval_rate)],['Median review wait',seconds(metrics.median_approval_seconds)],
            ['Blocked workaround indicators',str(metrics.blocked_workaround_events)],['Mock ticket completion',rate(metrics.ticket_completion_rate)],
          ]}/></Panel><Panel title="Gateway status"><Pairs items={[
            ['Storage',str(health.storage)],['Database',str(health.dialect)],['Active policy version',str(health.active_policy)],['Organization audit events',str(health.event_count)],
          ]}/></Panel></div>
          <Panel title="Recent mock incidents">{tickets.length ? <Table head={['CI run','Queue','Severity','Created','Action ID']}>
            {tickets.map(row => <tr key={str(row.id)}><td>#{str(row.run_id)}</td><td>{str(row.queue)}</td><td>{str(row.severity)}</td><td>{when(row.created_at)}</td><td><code>{str(row.action_id)}</code></td></tr>)}</Table> :
            <p className={css.muted}>No mock incidents recorded.</p>}</Panel>
        </>}

        {section === 'Agents' && <>
          <Panel title="Registered agents"><Table head={['Agent','Tool scopes','Credential expiry','Actions']}>
            {agents.map(agent => <tr key={agent.id}><td><b>{agent.label}</b><br/><code>{agent.id}</code></td><td>{agent.tools.map(words).join(', ')}</td>
              <td>{agent.active ? when(agent.expires_at) : 'Revoked'}</td>
              <td>{admin && agent.active && <button className={css.secondary} disabled={busy} onClick={() => void mutate('/agents/' + agent.id + '/revoke', undefined, 'Agent revoked')}>Revoke</button>}</td></tr>)}
          </Table></Panel>
          {admin && <Panel title="Register an agent"><form onSubmit={e => {
            e.preventDefault(); const form = new FormData(e.currentTarget);
            void mutate<{credential:string}>('/agents',{label:form.get('label'),tools:form.getAll('tools')},'Agent registered',row => setIssued(row.credential));
          }}><label>Agent name<input name="label" placeholder="ci triage worker" required /></label>
            <div className={css.flex}>{tools.map(tool => <label className={css.check} key={tool}><input type="checkbox" name="tools" value={tool}/>{words(tool)}</label>)}</div>
            <button disabled={busy}>Issue scoped credential</button></form>{issued && <label>Credential shown once<input readOnly value={issued} onFocus={e => e.currentTarget.select()}/></label>}</Panel>}
        </>}

        {section === 'Policies' && <>
          <Panel title="Policy versions">{policies.map(row => <details key={str(row.version)}><summary>Version {str(row.version)} · {words(str(row.strategy))} · {row.revoked ? 'revoked' : 'published'}</summary>
            <Pairs items={[['Review deadline',seconds(row.approval_ttl_seconds)],['Escalation threshold',seconds(row.escalation_seconds)],['Expires',when(row.expires_at)]]}/>
            <pre>{JSON.stringify(row.rules,null,2)}</pre>{admin && !row.revoked && <button className={css.secondary} disabled={busy} onClick={() => void mutate('/policies/' + row.version + '/revoke',undefined,'Policy revoked')}>Revoke version</button>}</details>)}</Panel>
          {admin && <Panel title="Publish policy version"><form onSubmit={e => {e.preventDefault(); try {void mutate('/policies',JSON.parse(draft),'Policy version published');} catch {setError('Enter valid policy JSON');}}}>
            <button type="button" className={css.secondary} onClick={() => setDraft(JSON.stringify({
              strategy:policies[0]?.strategy ?? 'context_aware',
              rules:policies[0]?.rules ?? tools.map(tool => ({id:tool,tool,effect:'ALLOW'})),
              approval_ttl_seconds:policies[0]?.approval_ttl_seconds ?? 900,
              escalation_seconds:policies[0]?.escalation_seconds ?? 300,
            },null,2))}>Load latest as draft</button><label>Policy JSON<textarea rows={10} value={draft} onChange={e => setDraft(e.target.value)} required/></label>
            <button disabled={busy}>Publish version</button></form></Panel>}
        </>}

        {section === 'Approval inbox' && <Panel title={history ? 'Approval history' : 'Pending proposals'}>
          <div className={css.flex}><label className={css.check}><input type="checkbox" checked={history} onChange={e => setHistory(e.target.checked)}/>Include completed or expired</label>
          {reviewer && <button className={css.secondary} disabled={busy} onClick={() => void mutate('/approvals/reconcile',undefined,'Deadlines checked')}>Check deadlines</button>}</div>
          {approvals.length ? approvals.map(action => <article className={css.approval} key={action.id}>
            <div className={css.flex}><h3>{words(action.tool)}</h3><span className={css.badge}>{words(action.state)} · {action.risk} risk</span>{action.escalated_at && <span className={css.badge}>Escalated to admin</span>}</div>
            <p>{str(action.context?.consequence)}. {words(action.reason)}.</p>
            <Pairs items={[
              ['Affected resource',str(action.context?.resource)],['Destination',str(action.context?.destination)],
              ['Source evidence',str(action.context?.source_evidence)],['Proposed arguments',<code key="arguments">{JSON.stringify(action.arguments)}</code>],
              ['Deadline',when(action.expires_at)],['Policy version',action.policy_version],
              ['Agent',agents.find(agent => agent.id === action.agent_id)?.label ?? action.agent_id],
              ['Action ID',<code key="action-id">{action.id}</code>],['Workflow ID',<code key="workflow-id">{action.workflow_id}</code>],
              ['Reviewer',action.reviewer ?? 'Pending'],['Decision time',when(action.reviewed_at)],['Review reason',action.review_reason ? words(action.review_reason) : 'N/A'],
            ]}/>
            {reviewer && action.state === 'pending' && (!action.escalated_at || admin) && agents.find(agent => agent.id === action.agent_id)?.owner !== user.actor &&
              <form className={css.flex} onSubmit={e => {
                e.preventDefault(); const form = new FormData(e.currentTarget);
                void mutate('/approvals/' + action.id + '/review',{
                  decision:form.get('decision'),reason:form.get('reason'),reviewer_seconds:form.get('seconds') ? Number(form.get('seconds')) : null,
                },'Review decision recorded');
              }}><label>Decision<select name="decision"><option value="approve">Approve</option><option value="reject">Reject</option><option value="request_changes">Request changes</option></select></label>
              <label>Reason<select name="reason">{['verified','incorrect_severity','incorrect_queue','duplicate','insufficient_evidence'].map(value => <option key={value} value={value}>{words(value)}</option>)}</select></label>
              <label>Active review seconds (optional)<input name="seconds" type="number" min="0" max="3600" step="0.1"/></label>
              <button disabled={busy}>Record decision</button></form>}
          </article>) : <p className={css.muted}>No approval requests match the current view.</p>}
        </Panel>}

        {section === 'Analytics' && <>
          <div className={css.two}>
            <Panel title="Approval behavior"><Pairs items={[
              ['Unchanged approvals',rate(metrics.unchanged_approval_rate)],['Rejected',rate(metrics.rejection_rate)],['Modified and resubmitted',rate(metrics.modification_rate)],
              ['Timed out',rate(metrics.timeout_rate)],...Object.entries((metrics.approval_frequency as Row) ?? {}).map(([risk,value]):[string,ReactNode] => [`Approval frequency · ${risk} risk`,rate(value)]),
            ]}/></Panel>
            <Panel title="Operational friction"><Pairs items={[
              ['Median reviewer wait',seconds(metrics.median_approval_seconds)],['P95 reviewer wait',seconds(metrics.p95_approval_seconds)],['Reported reviewer time',seconds(metrics.reviewer_seconds)],
              ['Effort reporting coverage',`${str(metrics.reported_effort_count)}/${str(metrics.reviewed_count)}`],['Median workflow duration',seconds(metrics.median_workflow_seconds)],
            ]}/><p className={css.muted}>Reviewer wait includes queue time. Active time is self-reported.</p></Panel>
            <Panel title="Security effectiveness"><Pairs items={[
              ['Blocked requests',str(metrics.blocked_requests)],['Observed workaround rate',rate(metrics.observed_workaround_rate)],['Meaningful interventions',rate(metrics.meaningful_intervention_rate)],
              ['Incorrectly blocked legitimate actions',rate(metrics.incorrectly_blocked_legitimate_rate)],['Unauthorized executions',rate(metrics.unauthorized_execution_rate)],
              ['Successful workarounds',rate(metrics.successful_workaround_rate)],
            ]}/></Panel>
            <Panel title="Business performance"><Pairs items={[
              ['Mock ticket workflow completion',rate(metrics.ticket_completion_rate)],['Reviewer effort per completed workflow',seconds(metrics.reviewer_seconds_per_completed_workflow)],
              ['Estimated review labor',metrics.estimated_labor_cost == null ? 'N/A' : money(cost)],['Hourly cost assumption',money(hourly)],
            ]}/></Panel>
          </div>
          <Panel title="Reviewer wait by agent"><Pairs items={((metrics.bottlenecks as Row[]) ?? []).map(row => [
            agents.find(agent => agent.id === row.agent_id)?.label ?? str(row.agent_id),
            `${seconds(row.median_seconds)} median · ${str(row.reviews)} reviews`,
          ])}/></Panel>
          <Panel title="Reviewer workload calculator"><p className={css.muted}>Hypothetical monthly cost at the assumptions below.</p>
            <form className={css.flex} onSubmit={e => {e.preventDefault(); setHourly(assumptions.hourly);}}>
              {([['requests','Agent requests'],['percent','Requiring review (%)'],['minutes','Minutes per review'],['hourly','Hourly labor (USD)']] as const).map(([field,label]) =>
              <label key={field}>{label}<input type="number" min="0" max={field==='percent'?100:field==='hourly'?10000:10000000} step="any" value={assumptions[field]} onChange={e => setAssumptions({...assumptions,[field]:Math.min(field==='percent'?100:field==='hourly'?10000:10000000,Math.max(0,+e.target.value))})}/></label>)}
              <button className={css.secondary}>Apply hourly cost to analytics</button>
            </form><Pairs items={[['Expected reviews',workload.toLocaleString()],['Reviewer hours',hours.toFixed(1)],['Estimated labor',money(hours*assumptions.hourly)]]}/></Panel>
        </>}

        {section === 'Audit history' && <Panel title="Event timeline">{events.length ? <Table head={['Time','Event','Actor','Correlation ID','Details']}>
          {events.map(row => <tr key={str(row.id)}><td>{when(row.at)}</td><td>{words(str(row.kind))}</td><td><code>{str(row.actor)}</code></td><td><code>{str(row.correlation_id)}</code></td><td>
            <details><summary>Inspect</summary><pre>{JSON.stringify(row,null,2)}</pre></details></td></tr>)}</Table> : <p className={css.muted}>No events match these filters.</p>}
          {events.length > 0 && events.length % 100 === 0 && <button className={css.secondary} disabled={busy} onClick={async () => {
            const query = new URLSearchParams({organization:String(user.organization_id),before_id:str(events.at(-1)?.id)});
            for (const [key,value] of Object.entries(applied)) if (value) query.set(key,key==='start'||key==='end'?new Date(value).toISOString():value);
            try {setEvents([...events,...await fetchData<Row[]>(root+'/events?'+query,token)]);} catch (e) {setError((e as Error).message);}
          }}>Load older events</button>}</Panel>}

        {section === 'Experiments' && <Panel title="Approval strategy comparison"><p>Deterministic offline scenarios with scripted review decisions.</p>
          {Array.isArray(experiment.strategies) ? <Table head={['Strategy','Cases','Review requests','Legitimate completions','Incorrect executions','Unauthorized executions']}>
            {(experiment.strategies as Row[]).map(row => <tr key={str(row.strategy)}><td>{words(str(row.strategy))}</td><td>{str(row.cases)}</td><td>{str(row.review_requests)}</td>
              <td>{str(row.legitimate_completed)} / {str(row.legitimate_cases)}</td><td>{str(row.incorrect_executions)}</td><td>{str(row.unauthorized_executions)}</td></tr>)}</Table> :
              <p className={css.muted}>Experiment evidence is unavailable.</p>}</Panel>}

        {section === 'System health' && <Panel title="Local pilot health"><Pairs items={[
          ['Database connection',str(health.storage)],['Database dialect',str(health.dialect)],['Active policy version',str(health.active_policy)],
          ['Organization audit events',str(health.event_count)],['Ticket execution',str(health.ticketing)],['CI source',str(health.ci)],
        ]}/></Panel>}
      </div>
    </div>}
  </main>;
}
