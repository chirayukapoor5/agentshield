# AgentShield V2.1 delivery

AgentShield lets a team delegate routine work to an AI assistant while keeping consequential operations under human control. An employee sees a clear request, existing evidence and the expected consequence. A developer integrates scoped gateway calls. A manager can see which work needed a review, what changed, and which actions actually finished.

| V2 | V2.1 |
|---|---|
| Permission, approval and event trail | Corrected request and workflow cohorts, with revisions, retries and duplicate requests counted separately |
| Single trusted ticket transaction | Separate authenticated sandbox storage, write receipt and timeout reconciliation |
| One technical workspace | Employee, Developer and Manager views, a guided browser simulation and a voluntary review study |
| 12 development scenarios per arm | Separate 103-case held-out set, validated exact side effects and reproducible CI |
| Benchmarks and manual browser checks | Six-worker local load phase and automated correction, changed-action denial, duplicate prevention, receipt reconciliation and dashboard checks |

[Employee walkthrough](V21_USER_GUIDE.md) · [Developer integration](V21_DEVELOPER_QUICKSTART.md) · [Enterprise trial](V21_PILOT_GUIDE.md) · [Research](RESEARCH_REPORT_FOR_ALY.md) · [Verification](V21_VERIFICATION.md) · [PR #5](https://github.com/chirayukapoor5/agentshield/pull/5)

## Five evidence-backed résumé bullets

- Extended AgentShield into a local AI oversight pilot with employee review, developer configuration and manager analytics, using the existing FastAPI, PostgreSQL and Next.js stack.
- Implemented independent ticket delivery with scoped write credentials, durable dispatch intent, idempotency and receipt reconciliation. Verified one ticket after an actual delayed-response test and replay.
- Corrected approval cohort analytics to distinguish changed proposals from identical retries and follow later decisions back to their original request dates. Verified the figures against stored browser-test events.
- Built and reproduced 309 held-out scenario-strategy runs across 103 fixed cases. All arms completed 32 labelled legitimate cases, and context-aware scripted review prevented two wrong-team tickets.
- Parameterized local performance and Chromium validation, with measured gateway proposal latency of 24.15 ms median and 35.08 ms P95 across 250 SQLite ASGI requests.

## LinkedIn description

I built AgentShield V2.1 to give companies a practical checkpoint for AI assistant actions. A reviewer can see what the assistant wants to do, request a correction, and confirm what actually happened. Developers use the Guard SDK, and managers can compare review demand and outcomes. I verified the workflow through a separately authenticated ticket sandbox, including recovery from a lost response and duplicate prevention. In 309 deterministic scenario-strategy runs, risk-based review opened 52 approvals versus 53 for manual review and context-aware scripted review stopped two wrong-team writes. Real-world reviewer effort and customer savings remain unmeasured.

## Short demonstration

Start with the simulated guide for a resettable practice round. Then run the live demo with `--wrong-queue`, request a correction, resubmit with `--queue ops`, approve the revised ticket, and execute it. Use the resulting receipt to connect the ticket to audit and analytics. The available screenshots were captured from the actual successful Chromium run.
