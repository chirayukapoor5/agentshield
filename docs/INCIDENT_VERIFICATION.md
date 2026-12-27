# Release verification and audit record

| Area | Observed result |
|---|---|
| Avyentra main baseline | 40 existing tests passed at `95f35c3` |
| Avyentra integration | 43 local tests passed, including authenticated HTTP policy and source checks and all five MCP calls over real stdio |
| Avyentra previous gates | 74/99 strict correct, 31/32 multi-document complete, 28/30 evidence-guard complete |
| AgentShield main baseline | 63 backend tests passed at `c1e1f71`; frontend production build passed |
| AgentShield integration | 72 backend tests passed on SQLite; Alembic upgrade and schema check passed |
| AgentShield PostgreSQL | 23 governance, evidence, sandbox and review-study tests passed on an isolated verification DB; Alembic upgrade and schema check passed |
| Existing SDK and CI MCP | 107 SDK and 78 MCP tests passed locally after installing the established optional test dependency |
| Browser | Chromium requested the wrong-team correction, approved the evidence-bound replacement, saw the receipt ID and checked the audit timeline |
| Browser companion negative check | The workspace operator restricted the ownership record. The gateway denied the new action and a direct sandbox check returned no receipt |
| Independent sandbox | The browser verifier fetched the receipt using the private sandbox API and matched the ticket and receipt IDs to the gateway and dashboard |
| Changed evidence and timeouts | Regression tests exercised snapshot changes before review, before dispatch, and before retry; held-out scripted C reconciled an actual commit-after-timeout once |
| Previous AgentShield experiments | The original governance and held-out experiment JSON both reproduced the committed data |

The confirmed Docker demo created one routine IT Operations ticket with receipt `05cf93cc-3912-4abd-81d9-f1852939b22b`. Step-by-step browser proof stores the receipt with the review, policy and execution event types. The containers used a loopback browser/API, private Avyentra and sandbox networks, and a separate PostgreSQL database. One runtime sample totaled roughly 779 MiB across the five containers after browser warm-up. CPU jobs overlapped during measurement. [Evidence review](images/incident-review.png) · [Ticket screen](images/incident-ticket.png) · [Independent receipt check](../evaluation/incidents/results/browser-positive.json) · [No-write check](../evaluation/incidents/results/browser-negative.json)

## Retained failed attempts and scope

The initial AgentShield baseline command used a read-only mount for its default temporary database. It failed to open the file. The corrected run used a writable temporary path with the same main commit. The earliest SDK command missed its established scikit-learn test dependency and was rerun with the dependency.

Early Windows replay attempts completed some or all cases but could not save reports after subprocess or SQLite handle cleanup failed. The harness was fixed to stop child interpreters and close the independent receipt connection explicitly. The retained final replay uses the same cases and scorer. The development prompt repair was committed before the model holdout. No failed V3 or previous AgentShield evaluation artifacts were deleted.

A PostgreSQL verification invocation inherited the first Compose project's live fictional sandbox address; its transaction rollback test failed and created synthetic test tickets in that disposable project. The first browser run correctly hit the sandbox's duplicate protection. The PostgreSQL suite then passed with an isolated database and no shared sandbox endpoint. The browser check passed on a new Compose project with fresh, separately isolated volumes. This caught a fixture isolation mistake in the verification commands. No real enterprise system was involved.

The production gaps are described in the [threat model](INCIDENT_THREAT_MODEL.md). Browser automation, role-based access, and policy/recovery tests cover this pilot's tested identities, records and failure modes.
