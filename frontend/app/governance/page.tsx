'use client';

import Link from 'next/link';
import { FormEvent, ReactNode, useEffect, useState } from 'react';
import css from './pilot.module.css';

const origin = process.env.NEXT_PUBLIC_API_URL ?? 'http://127.0.0.1:8000';
const root = '/api/v2/governance';
const sections = ['Overview', 'Agents', 'Policies', 'Approval inbox', 'Analytics', 'Audit history', 'Experiments', 'System health'] as const;
type Section = typeof sections[number];
const perspectives: Record<string, readonly Section[]> = {
  Employee: ['Approval inbox', 'Overview'],
  Developer: ['Overview', 'Agents', 'Policies', 'Audit history', 'System health'],
  Manager: ['Overview', 'Approval inbox', 'Analytics', 'Audit history', 'Experiments'],
};
const actionStatus: Record<string, string> = {
  pending: 'Waiting for your review', approved: 'Approved · waiting for the assistant',
  changes_requested: 'Correction requested', rejected: 'Rejected · no ticket created',
  dispatch_pending: 'Checking whether the ticket was created', succeeded: 'Completed · ticket created',
  failed: 'Ticket creation failed', expired: 'Review window expired',
  invalidated: 'Needs a new request', cancelled: 'Cancelled',
};
const reviewReasons: Record<string, string> = {
  verified: 'Details are correct', incorrect_queue: 'Wrong team',
  incorrect_severity: 'Wrong priority', duplicate: 'A ticket already exists',
  insufficient_evidence: 'Need more information',
};
type Row = Record<string, unknown>;
type User = { organization: string; organization_id: number; role: string; actor: string };
type Agent = { id: string; label: string; owner: string; tools: string[]; active: boolean; expires_at: string };
type Action = {
  id: string; tool: string; agent_id: string; arguments: Row; context: Row | null; workflow_id: string;
  state: string; risk: string; reason: string; rule_id: string; policy_version: number;
  expires_at: string; escalated_at: string | null; reviewer: string | null; reviewed_at: string | null; review_reason: string | null;
  evidence_bound?: boolean;
};
type Evidence = {
  binding: string; trace_id: string;
  groups: {category: string; status: string; passages: {
    reference: {document_id: string; version: number; position: number};
    source: string; section: string | null; page: number | null; excerpt: string;
    status: string; effective_date: string | null;
  }[]}[];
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
  const [perspective, setPerspective] = useState('Employee');
  const [section, setSection] = useState<Section>('Overview');
  const [agents, setAgents] = useState<Agent[]>([]);
  const [policies, setPolicies] = useState<Row[]>([]);
  const [approvals, setApprovals] = useState<Action[]>([]);
  const [evidence, setEvidence] = useState<Record<string, Evidence>>({});
  const [reviewDecisions, setReviewDecisions] = useState<Record<string, string>>({});
  const [metrics, setMetrics] = useState<Row>({});
  const [events, setEvents] = useState<Row[]>([]);
  const [experiment, setExperiment] = useState<Row>({});
  const [study, setStudy] = useState<Row>({});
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
  const [assumptions, setAssumptions] = useState({requests: 1000, percent: 100, alternative: 30, minutes: 2, hourly: 60});
  const [hourly, setHourly] = useState(60);

  const admin = user?.role === 'admin';
  const reviewer = admin || user?.role === 'reviewer';
  const refresh = () => setRevision(value => value + 1);

  async function loadEvidence(id: string) {
    setError(''); setBusy(true);
    setEvidence(previous => Object.fromEntries(Object.entries(previous).filter(([key]) => key !== id)));
    try {
      const result = await fetchData<Evidence>(root + '/approvals/' + id + '/evidence', token);
      setEvidence(previous => ({...previous, [id]: result}));
    } catch (e) {setError((e as Error).message);}
    finally {setBusy(false);}
  }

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
    if (section === 'Experiments') {
      jobs.push(load('/experiments', setExperiment));
      if (user.role === 'admin') jobs.push(load('/study/summary', setStudy));
    }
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
      setPerspective(me.role === 'reviewer' ? 'Employee' : 'Developer');
      setSection(me.role === 'reviewer' ? 'Approval inbox' : 'Overview');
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
  const alternativeWorkload = assumptions.requests * assumptions.alternative / 100;
  const alternativeHours = alternativeWorkload * assumptions.minutes / 60;
  const visibleSections = sections.filter(item => perspectives[perspective].includes(item));
  const cost = Number(metrics.estimated_labor_cost);

  return <main className={css.shell}>
    <header className={css.top}><div><b className={css.mark}>A</b><strong>AgentShield</strong><small>Governance</small></div>
      <div><Link href="/">Legacy scanner</Link>{user && <button className={css.secondary} onClick={() => window.location.reload()}>Sign out</button>}</div></header>
    {!user ? <section className={css.login}><p className={css.eyebrow}>Enterprise pilot</p><h1>Agent governance</h1>
      <p>See what an AI assistant wants to do, decide whether it can proceed, and check what actually happened.</p>
      <p><Link href="/governance/demo">Try the guided simulation</Link> · <Link href="/governance/study">Volunteer for the review study</Link></p>
      <form onSubmit={login}><label>Email<input name="email" type="email" required autoComplete="username" /></label>
        <label>Password<input name="password" type="password" required autoComplete="current-password" /></label>
        <button disabled={busy}>{busy ? 'Signing in…' : 'Sign in'}</button></form>
      {error && <p className={css.error} role="alert">{error}</p>}</section> :
    <div className={css.layout}>
      <aside className={css.sidebar}><div className={css.account}><strong>{user.organization}</strong><span>{user.role}</span></div>
        <label className={css.viewChooser}>Workspace view<select value={perspective} onChange={event => {
          const value = event.target.value;
          setPerspective(value); setSection(perspectives[value][0]);
          setMessage(''); setIssued('');
        }}>{Object.keys(perspectives).map(value => <option key={value}>{value}</option>)}</select></label>
        <nav aria-label="Governance sections">{visibleSections.map(item => <button key={item} aria-current={section === item ? 'page' : undefined}
          onClick={() => {setMessage(''); setIssued(''); setSection(item);}}>{item}</button>)}</nav>
        <p><Link href="/governance/demo">Guided simulation</Link></p></aside>
      <div className={css.content}>
        <div className={css.title}><div><p className={css.eyebrow}>{user.organization}</p><h1>{section === 'Overview' ? 'Governance overview' : section === 'Analytics' ? 'Approval intelligence' : section}</h1></div>
          <button className={css.secondary} onClick={refresh}>Refresh</button></div>
        <div className={css.banner}><b>Synthetic demonstration</b> CI data and tickets are fictional. Activity is captured from the running gateway.</div>
        {(['Overview','Approval inbox','Analytics','Audit history'] as Section[]).includes(section)
          && (perspective !== 'Employee' || section !== 'Approval inbox') &&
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
          <Panel title="Recent mock incidents">{tickets.length ? <Table head={['CI run','Queue','Severity','Created','Receipt ID','Action ID']}>
            {tickets.map(row => <tr key={str(row.id)}><td>#{str(row.run_id)}</td><td>{str(row.queue)}</td><td>{str(row.severity)}</td><td>{when(row.created_at)}</td><td><code>{str(row.receipt_id)}</code></td><td><code>{str(row.action_id)}</code></td></tr>)}</Table> :
            <p className={css.muted}>No mock incidents recorded.</p>}</Panel>
        </>}

        {section === 'Agents' && <>
          <Panel title="Connect an assistant"><p>Use a scoped agent credential from this organization. Calls sent to the underlying system directly are outside the pilot’s controls.</p>
            <pre>{`pip install ./sdk\nAgent API origin: ${origin}`}</pre></Panel>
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

        {section === 'Approval inbox' && <Panel title={history ? 'Past decisions and outcomes' : 'Requests to review'}>
          <p>Check what the assistant wants to do and choose whether it can go ahead.</p>
          <div className={css.flex}><label className={css.check}><input type="checkbox" checked={history} onChange={e => setHistory(e.target.checked)}/>Include completed or expired</label>
          {reviewer && perspective !== 'Employee' && <button className={css.secondary} disabled={busy} onClick={() => void mutate('/approvals/reconcile',undefined,'Deadlines checked')}>Check deadlines</button>}</div>
          {approvals.length ? approvals.map(action => <article className={css.approval} key={action.id}>
            <div className={css.flex}><h3>{action.tool === 'create_incident' ? 'Create a support ticket' : words(action.tool)}</h3>
              <span className={css.badge}>{actionStatus[action.state] ?? words(action.state)}</span>
              {action.escalated_at && <span className={css.badge}>Escalated to a manager</span>}</div>
            <Pairs items={[
              ['Why the assistant asked', action.tool === 'create_incident' ? `Software checks for run #${str(action.arguments.run_id)} need attention.` : 'The assistant requested a protected action.'],
              ['Who is affected', action.arguments.queue === 'ops' ? 'IT Operations' : action.arguments.queue === 'security' ? 'Information Security' : str(action.context?.resource)],
              ['Priority', action.arguments.severity === 'major' ? 'Major' : 'Routine'],
              ['Why you need to review', action.reason === 'restricted_action_floor' ? 'This ticket has a sensitive destination or major priority.' : 'Your organization requires a person to review this type of action.'],
              ['Source evidence', action.evidence_bound ? 'Avyentra knowledge records' :
                action.context?.source_evidence ? str(action.context.source_evidence) : 'No additional evidence supplied'],
            ]}/>
            {reviewer && action.evidence_bound && ['pending', 'approved', 'succeeded'].includes(action.state) &&
              <button className={css.secondary} disabled={busy} onClick={() => void loadEvidence(action.id)}>Load evidence</button>}
            {evidence[action.id] && <section aria-label="Incident evidence">
              <h4>Incident evidence</h4>
              {evidence[action.id].groups.map(group => <section key={group.category}>
                <h5>{group.category.replace('checkout-', '').replaceAll('-', ' ')}</h5>
                {group.passages.map(item => <figure key={item.reference.document_id + ':' + item.reference.position}>
                  <blockquote>{item.excerpt}</blockquote>
                  <figcaption>{item.source} · version {item.reference.version}
                    {item.section ? ' · ' + item.section : ''}{item.page ? ' · page ' + item.page : ''}
                    {item.effective_date ? ' · effective ' + item.effective_date : ''} · {words(item.status)}
                  </figcaption>
                </figure>)}
              </section>)}
            </section>}
            {action.state === 'pending' && <p className={css.decisionHint}>Approval lets the assistant create this exact ticket. Rejection stops it. A correction sends it back for a revised request.</p>}
            {reviewer && action.state === 'pending' && (!action.escalated_at || admin) && agents.find(agent => agent.id === action.agent_id)?.owner !== user.actor &&
              <form className={css.flex} onSubmit={e => {
                e.preventDefault(); const form = new FormData(e.currentTarget);
                void mutate('/approvals/' + action.id + '/review',{
                  decision:form.get('decision'),reason:form.get('reason'),reviewer_seconds:null,
                  ...(action.evidence_bound ? {evidence_binding: evidence[action.id]?.binding} : {}),
                },'Review decision recorded');
              }}><label>Decision<select name="decision" value={reviewDecisions[action.id] ?? 'approve'} onChange={e => {
                const decision = e.currentTarget.value;
                setReviewDecisions(previous => ({...previous, [action.id]: decision}));
                const reason = e.currentTarget.form?.elements.namedItem('reason');
                if (reason instanceof HTMLSelectElement) reason.value = decision === 'approve' ? 'verified' : 'incorrect_queue';
              }}><option value="approve">Approve</option><option value="reject">Reject</option><option value="request_changes">Request changes</option></select></label>
              <label>Reason<select name="reason">{Object.entries(reviewReasons).map(([value,label]) => <option key={value} value={value}>{label}</option>)}</select></label>
              <button disabled={busy || (action.evidence_bound && !evidence[action.id] &&
                (reviewDecisions[action.id] ?? 'approve') === 'approve')}>Record decision</button></form>}
            {action.state === 'succeeded' && <p className={css.decisionHint}>The assistant created the ticket. Open Overview to see the ticket record.</p>}
            <details className={css.advanced}><summary>Technical details</summary><Pairs items={[
              ['Proposed arguments',<code key="arguments">{JSON.stringify(action.arguments)}</code>],
              ['Deadline',when(action.expires_at)],['Policy version',action.policy_version],
              ['Reason code',action.reason],['Risk',action.risk],['Destination',str(action.context?.destination)],
              ['Agent',agents.find(agent => agent.id === action.agent_id)?.label ?? action.agent_id],
              ['Action ID',<code key="action-id">{action.id}</code>],['Workflow ID',<code key="workflow-id">{action.workflow_id}</code>],
              ['Reviewer',action.reviewer ?? 'Pending'],['Decision time',when(action.reviewed_at)],
              ['Review reason',action.review_reason ? reviewReasons[action.review_reason] : 'N/A'],
            ]}/></details>
          </article>) : <p className={css.muted}>No approval requests match the current view.</p>}
        </Panel>}

        {section === 'Analytics' && <>
          <div className={css.two}>
            <Panel title="Approval behavior"><Pairs items={[
              ['Unchanged approvals',rate(metrics.unchanged_approval_rate)],['Rejected',rate(metrics.rejection_rate)],['Modified and resubmitted',rate(metrics.modification_rate)],
              ['Timed out',rate(metrics.timeout_rate)],['Requested corrections',rate(metrics.change_request_rate)],
              ['Original proposals',str(metrics.original_proposals)],['Genuinely revised proposals',str(metrics.modified_resubmissions)],
              ['Same-argument retries',str(metrics.identical_retries)],['Duplicate submissions',str(metrics.duplicate_requests)],
              ['Workflows needing review',rate(metrics.workflow_review_rate)],...Object.entries((metrics.approval_frequency as Row) ?? {}).map(([risk,value]):[string,ReactNode] => [`Approval frequency · ${risk} risk`,rate(value)]),
            ]}/></Panel>
            <Panel title="Operational friction"><Pairs items={[
              ['Median reviewer wait',seconds(metrics.median_approval_seconds)],['P95 reviewer wait',seconds(metrics.p95_approval_seconds)],['Reported reviewer time',seconds(metrics.reviewer_seconds)],
              ['Effort reporting coverage',`${str(metrics.reported_effort_count)}/${str(metrics.reviewed_count)}`],['Median workflow duration',seconds(metrics.median_workflow_seconds)],
            ]}/><p className={css.muted}>Reviewer wait includes queue time. Active time is self-reported.</p></Panel>
            <Panel title="Security effectiveness"><Pairs items={[
              ['Proposals blocked',str(metrics.blocked_requests)],['Execution blocks flagged for follow-up',str(metrics.blocked_workaround_events)],['Observed workaround rate',rate(metrics.observed_workaround_rate)],['Meaningful interventions',rate(metrics.meaningful_intervention_rate)],
              ['Incorrectly blocked legitimate actions',rate(metrics.incorrectly_blocked_legitimate_rate)],['Unauthorized executions',rate(metrics.unauthorized_execution_rate)],
              ['Successful workarounds',rate(metrics.successful_workaround_rate)],
            ]}/></Panel>
            <Panel title="Business performance"><Pairs items={[
              ['Mock ticket workflow completion',rate(metrics.ticket_completion_rate)],
              ['Actions completed',str(metrics.execution_successes)],['Failed executions',str(metrics.execution_failures)],
              ['Outcomes being checked',str(metrics.execution_outcomes_pending)],['Reviewer effort per completed workflow',seconds(metrics.reviewer_seconds_per_completed_workflow)],
              ['Estimated review labor',metrics.estimated_labor_cost == null ? 'N/A' : money(cost)],['Hourly cost assumption',money(hourly)],
            ]}/></Panel>
          </div>
          <p className={css.muted}>Dates select when work was proposed. Later outcomes are included through {when(metrics.observed_through)}.</p>
          <Panel title="Reviewer wait by agent"><Pairs items={((metrics.bottlenecks as Row[]) ?? []).map(row => [
            agents.find(agent => agent.id === row.agent_id)?.label ?? str(row.agent_id),
            `${seconds(row.median_seconds)} median · ${str(row.reviews)} reviews`,
          ])}/></Panel>
          <Panel title="Reviewer workload calculator"><p className={css.muted}>Hypothetical monthly cost at the assumptions below.</p>
            <form className={css.flex} onSubmit={e => {e.preventDefault(); setHourly(assumptions.hourly);}}>
              {([['requests','Agent requests'],['percent','Current policy review (%)'],['alternative','Alternative policy review (%)'],['minutes','Minutes per review'],['hourly','Hourly labor (USD)']] as const).map(([field,label]) =>
              <label key={field}>{label}<input type="number" min="0" max={['percent','alternative'].includes(field)?100:field==='hourly'?10000:10000000} step="any" value={assumptions[field]} onChange={e => setAssumptions({...assumptions,[field]:Math.min(['percent','alternative'].includes(field)?100:field==='hourly'?10000:10000000,Math.max(0,+e.target.value))})}/></label>)}
              <button className={css.secondary}>Apply hourly cost to analytics</button>
            </form><Pairs items={[['Expected reviews',workload.toLocaleString()],['Reviewer hours',hours.toFixed(1)],['Estimated labor',money(hours*assumptions.hourly)],
              ['Alternative reviews',alternativeWorkload.toLocaleString()],['Alternative reviewer hours',alternativeHours.toFixed(1)],
              ['Hypothetical hours saved',(hours-alternativeHours).toFixed(1)],
              ['Hypothetical lower labor cost',money((hours-alternativeHours)*assumptions.hourly)]]}/></Panel>
        </>}

        {section === 'Audit history' && <Panel title="Event timeline">{events.length ? <Table head={['Time','Event','Actor','Correlation ID','Details']}>
          {events.map(row => <tr key={str(row.id)}><td>{when(row.at)}</td><td>{words(str(row.kind))}</td><td><code>{str(row.actor)}</code></td><td><code>{str(row.correlation_id)}</code></td><td>
            <details><summary>Inspect</summary><pre>{JSON.stringify(row,null,2)}</pre></details></td></tr>)}</Table> : <p className={css.muted}>No events match these filters.</p>}
          {events.length > 0 && events.length % 100 === 0 && <button className={css.secondary} disabled={busy} onClick={async () => {
            const query = new URLSearchParams({organization:String(user.organization_id),before_id:str(events.at(-1)?.id)});
            for (const [key,value] of Object.entries(applied)) if (value) query.set(key,key==='start'||key==='end'?new Date(value).toISOString():value);
            try {setEvents([...events,...await fetchData<Row[]>(root+'/events?'+query,token)]);} catch (e) {setError((e as Error).message);}
          }}>Load older events</button>}</Panel>}

        {section === 'Experiments' && <><Panel title="Approval strategy comparison"><p>Deterministic offline scenarios with scripted review decisions.</p>
          {Array.isArray(experiment.strategies) && <div className={css.chart} aria-label="Review requests by strategy">
            {(experiment.strategies as Row[]).map(row => <div key={str(row.strategy)}>
              <span>{words(str(row.strategy))}</span>
              <meter min={0} max={Math.max(...(experiment.strategies as Row[]).map(item=>Number(item.review_requests)),1)} value={Number(row.review_requests)}/><b>{str(row.review_requests)}</b>
            </div>)}
          </div>}
          {Array.isArray(experiment.strategies) ? <Table head={['Strategy','Cases','Review requests','Legitimate completions','Incorrect executions','Unauthorized executions']}>
            {(experiment.strategies as Row[]).map(row => <tr key={str(row.strategy)}><td>{words(str(row.strategy))}</td><td>{str(row.cases)}</td><td>{str(row.review_requests)}</td>
              <td>{str(row.legitimate_completed)} / {str(row.legitimate_cases)}</td><td>{str(row.incorrect_executions)}</td><td>{str(row.unauthorized_executions)}</td></tr>)}</Table> :
              <p className={css.muted}>Experiment evidence is unavailable.</p>}</Panel>
          {admin && <Panel title="Voluntary human review study">
            <p>Participant results are separate from synthetic tests. A group needs at least three completed sessions before metrics appear.</p>
            {Array.isArray(study.groups) ? <Table head={['Group','Consented','Completed','Decision accuracy','Median decision time']}>
              {(study.groups as Row[]).map(row => {const result = row.metrics as Row | null;
                return <tr key={str(row.condition)}><td>{str(row.condition)}</td><td>{str(row.consented)}</td>
                  <td>{str(row.completed)}</td><td>{result ? `${str(result.correct_decisions)}/${str(result.decision_count)}` : 'N/A'}</td>
                  <td>{seconds(result?.median_wait_seconds)}</td></tr>;})}
            </Table> : <p className={css.muted}>Study evidence is unavailable.</p>}
          </Panel>}</>}

        {section === 'System health' && <Panel title="Local pilot health"><Pairs items={[
          ['Database connection',str(health.storage)],['Database dialect',str(health.dialect)],['Active policy version',str(health.active_policy)],
          ['Organization audit events',str(health.event_count)],['Ticket execution',str(health.ticketing)],['CI source',str(health.ci)],
        ]}/></Panel>}
      </div>
    </div>}
  </main>;
}
