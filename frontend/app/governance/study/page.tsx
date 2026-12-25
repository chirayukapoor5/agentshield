'use client';

import Link from 'next/link';
import {FormEvent, useEffect, useRef, useState} from 'react';
import css from '../pilot.module.css';

const origin = process.env.NEXT_PUBLIC_API_URL ?? 'http://127.0.0.1:8000';
type Task = {complete: boolean; position: number; total: number; title: string; proposal: string; effect: string; evidence?: string};
const reasons = {verified: 'Details are correct', incorrect_queue: 'Wrong team', incorrect_severity: 'Wrong priority',
  duplicate: 'Already reported', insufficient_evidence: 'Need more information'};

async function post<T>(path: string, token: string, body?: unknown): Promise<T> {
  const response = await fetch(origin + '/api/v2/governance/study' + path, {
    method: 'POST', headers: {...(token ? {Authorization:'Bearer '+token} : {}),
      ...(body === undefined ? {} : {'Content-Type':'application/json'})},
    ...(body === undefined ? {} : {body:JSON.stringify(body)}),
  }).catch(() => {
    throw new Error('Could not reach the study service. Check that the local pilot is running, then try again.');
  });
  const result = await response.json();
  if (!response.ok) throw new Error(typeof result.detail === 'string' ? result.detail : 'Study request failed.');
  return result;
}

export default function ReviewStudy() {
  const [token, setToken] = useState('');
  const [caseInfo, setCaseInfo] = useState<Task | null>(null);
  const [consented, setConsented] = useState(false);
  const [decision, setDecision] = useState('approve');
  const [reason, setReason] = useState('verified');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [withdrawn, setWithdrawn] = useState(false);
  const active = useRef(0);

  useEffect(() => {
    active.current = 0;
    if (!caseInfo || caseInfo.complete) return;
    let last = performance.now();
    const timer = window.setInterval(() => {
      const now = performance.now();
      if (document.visibilityState === 'visible' && document.hasFocus()) active.current += Math.min(now - last, 500);
      last = now;
    },250);
    return () => window.clearInterval(timer);
  },[caseInfo]);

  async function fetchNext(session: string) {
    setCaseInfo(await post<Task>('/next',session));
    setDecision('approve'); setReason('verified');
  }

  async function act(operation: () => Promise<void>) {
    setError(''); setBusy(true);
    try {await operation();}
    catch (e) {setError((e as Error).message);}
    finally {setBusy(false);}
  }

  return <main className={css.shell}><div className={css.guide}>
    <header><Link href="/governance">Back to live pilot</Link><p className={css.eyebrow}>Voluntary approval study</p><h1>Help us test how people review AI requests</h1></header>
    {error && <p role="alert" className={css.error}>{error}</p>}
    {!token && !withdrawn && <section className={css.panel}><h2>Before you begin</h2>
      <p>You’ll review six fictional requests. For each, decide whether to approve it, reject it, or ask for a correction. Read the proposed effect and use any evidence provided.</p>
      <p>Participation is voluntary. The pilot stores a random session code, your decisions, elapsed time and an estimate of time with the page visible and focused. It asks for no name or email. Nothing in the study executes an action.</p>
      <p>Results are summarized by group. You can withdraw your responses using the button on this page while your session is open. Leave the tab open if you plan to withdraw later.</p>
      <label className={css.check}><input type="checkbox" checked={consented} onChange={e => setConsented(e.target.checked)}/>I agree to participate and have these study measurements recorded.</label>
      <button disabled={!consented||busy} onClick={() => void act(async () => {
        const session = await post<{study_token:string}>('/consent','',{agreed:true, consent_version:'2026-12-v1'});
        setToken(session.study_token);
        await fetchNext(session.study_token);
      })}>Start the study</button></section>}
    {caseInfo && !caseInfo.complete && !withdrawn && <section className={css.panel}>
      <p>Request {caseInfo.position + 1} of {caseInfo.total}</p><progress value={caseInfo.position} max={caseInfo.total}/>
      <h2>{caseInfo.title}</h2><p>{caseInfo.proposal}</p><h3>What would happen</h3><p>{caseInfo.effect}</p>
      <h3>Evidence available</h3><p>{caseInfo.evidence ?? 'No additional evidence was provided with this request.'}</p>
      <form className={css.flex} onSubmit={(event:FormEvent<HTMLFormElement>) => {
        event.preventDefault();
        void act(async () => {
          await post('/answers/'+caseInfo.position,token,{decision,reason,reviewer_seconds:Math.min(active.current/1000,3600)});
          setCaseInfo(null);
          await fetchNext(token);
        });
      }}>
        <label>Decision<select value={decision} onChange={event => {
          const value=event.target.value; setDecision(value); setReason(value==='approve'?'verified':'insufficient_evidence');
        }}><option value="approve">Approve</option><option value="reject">Reject</option><option value="request_changes">Request changes</option></select></label>
        <label>Reason<select value={reason} onChange={event => setReason(event.target.value)}>{Object.entries(reasons).filter(([id])=>(id==='verified')===(decision==='approve')).map(([id,label])=><option key={id} value={id}>{label}</option>)}</select></label>
        <button disabled={busy}>Record decision</button>
      </form>
    </section>}
    {token && !caseInfo && !withdrawn && <button disabled={busy} onClick={() => void act(() => fetchNext(token))}>Continue study</button>}
    {caseInfo?.complete && !withdrawn && <section className={css.panel}><h2>Study complete</h2><p>Thank you. Your decisions have been recorded.</p></section>}
    {token && !withdrawn && <button className={css.secondary} disabled={busy} onClick={() => void act(async () => {
      await post('/withdraw',token); setWithdrawn(true);
    })}>Withdraw my responses</button>}
    {withdrawn && <p role="status">Your session has been excluded from study results.</p>}
  </div></main>;
}
