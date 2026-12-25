'use client';

import Link from 'next/link';
import {useState} from 'react';
import css from '../pilot.module.css';

type Stage = 'detect' | 'review' | 'correction' | 'revised' | 'approved' | 'complete' | 'rejected' | 'expired';
type Scenario = 'correction' | 'routine' | 'expiry' | 'duplicate';
const destination = {wrong: 'Information Security', right: 'IT Operations'};
const labels: Record<Scenario, string> = {
  correction: 'Correct the wrong team', routine: 'Allow a routine task',
  expiry: 'Let a request expire', duplicate: 'Block a duplicate ticket',
};

export default function GuidedExample() {
  const [scenario, setScenario] = useState<Scenario>('correction');
  const [stage, setStage] = useState<Stage>('detect');
  const [events, setEvents] = useState<string[]>([]);
  const [duplicate, setDuplicate] = useState(false);
  const [team, setTeam] = useState(destination.wrong);
  function next(value: Stage, event: string) {
    setStage(value);
    setEvents(previous => [...previous, event]);
  }
  function reset(value = scenario) {
    setScenario(value); setStage('detect'); setEvents([]); setDuplicate(false);
    setTeam(value === 'correction' ? destination.wrong : destination.right);
  }
  const inReview = stage === 'review' || stage === 'revised';
  return <main className={css.shell}><div className={css.guide}>
    <header><Link href="/governance">Back to live pilot</Link><p className={css.eyebrow}>AgentShield guided example</p><h1>Review an AI assistant’s request</h1></header>
    <div className={css.banner}><b>Browser simulation</b> This walkthrough uses fictional data. It does not create tickets or send data to the live pilot.</div>
    <label>Choose a scenario<select value={scenario} onChange={event => reset(event.target.value as Scenario)}>
      {Object.entries(labels).map(([id,label]) => <option key={id} value={id}>{label}</option>)}
    </select></label>
    <section className={css.panel}>
      {stage === 'detect' && <><h2>The assistant found a software problem</h2><p>One software check failed. The assistant collected the test summary and can prepare a support ticket.</p>
        <button onClick={() => scenario === 'routine' ? next('approved','Routine ticket permitted') : next('review','Ticket proposed for review')}>Prepare support ticket</button></>}
      {inReview && <><h2>{stage === 'revised' ? 'The assistant revised the ticket' : 'The assistant wants to open a support ticket'}</h2>
        <p>It would send a major software issue to <b>{team}</b>. Your decision controls whether this exact ticket can be created.</p>
        <p>The software check belongs to <b>IT Operations</b>. One of 19 checks failed.</p>
        <button onClick={() => next('approved', 'The proposed ticket was approved')}>Approve</button>
        <button className={css.secondary} onClick={() => next('rejected','Reviewer rejected the ticket')}>Reject</button>
        <button className={css.secondary} onClick={() => next('correction','Reviewer requested a team correction')}>Request team correction</button>
        {scenario === 'expiry' && <button className={css.secondary} onClick={() => next('expired','Review deadline passed')}>Advance past the deadline</button>}
      </>}
      {stage === 'correction' && <><h2>The ticket is on hold</h2><p>The assistant can switch the team to IT Operations and send it back for a fresh review.</p>
        <button onClick={() => {setTeam(destination.right); next('revised','Revised ticket proposed for IT Operations');}}>Send corrected ticket</button></>}
      {stage === 'approved' && <><h2>The assistant can proceed</h2><p>The authorization covers this version of the ticket.</p>
        <button onClick={() => next('complete','Simulated ticket DEMO-9002 created')}>Let the assistant create the ticket</button></>}
      {stage === 'complete' && <><h2>One simulated ticket was created</h2><p>DEMO-9002 is assigned to {team}.</p>
        {scenario === 'duplicate' && <button disabled={duplicate} onClick={() => {
          setDuplicate(true); setEvents(previous => [...previous,'Second use of the approval was blocked']);
        }}>Try the same action again</button>}
        {duplicate && <p role="status">The repeated action was blocked. The ticket count is still one.</p>}</>}
      {(stage === 'rejected' || stage === 'expired') && <><h2>{stage === 'expired' ? 'The request expired' : 'The reviewer rejected the request'}</h2><p>No simulated ticket was created.</p></>}
    </section>
    <section className={css.panel}><h2>What happened</h2>{events.length ? <ol aria-live="polite">{events.map((event,index) => <li key={index}>{event}</li>)}</ol> : <p>The walkthrough has just started.</p>}</section>
    <button className={css.secondary} onClick={() => reset()}>Reset walkthrough</button>
  </div></main>;
}
