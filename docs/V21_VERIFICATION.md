# AgentShield V2.1 verification

## Before and after

| V2 baseline | V2.1 verified path |
|---|---|
| Legacy scanner, Guard SDK, and fixture CI demo | Existing entry points retained. Added readable Employee, Developer and Manager views. |
| Approval tied to original action | Same binding, with a reviewer correction and revised approval journey. |
| Ticket table written inside the gateway transaction | Independent authenticated SQLite sandbox with atomic idempotent writes and receipts, plus a gateway projection. |
| Parent-linked actions treated as modified in some approval counts | Request-level histories distinguish corrections, retries, duplicates, expiry and outcomes. Workflow cohorts report independently. |
| 12 development scenarios per arm and a manual browser script | 103 separately declared held-out cases per arm and an automated browser CI job. |
| Hypothetical workload only | Policy-to-policy calculator and optional consented study. Human results remain N/A. |

## Verification performed

- Reproduced 56 baseline backend tests and 189 SDK, MCP and stress checks at the starting revision. Confirmed five baseline checks on PR #5 and rebuilt the baseline Next.js frontend.
- Ran 63 backend tests on SQLite and 14 governance, downstream and study tests on PostgreSQL. Fresh SQLite and PostgreSQL migrated to `0003_review_study` with no Alembic drift.
- Ran Chromium against newly seeded Windows laptop environments with both SQLite and PostgreSQL gateways. The browser displayed the original request, submitted a correction, approved the revised action and verified the independent receipt, audit, analytics and narrow layout. The runner registered a scoped agent, denied its write and checked isolation with a second tenant. Playwright acted as the test reviewer, so this is engineering evidence.
- The independent service rejected an unauthenticated write. Automated tests checked expired and wrong-tenant actions against its store and found zero writes.
- In the PostgreSQL end-to-end fault run, a loopback proxy delayed the actual response after the sandbox had committed the ticket. The gateway returned a pending outcome. A receipt lookup recovered the outcome. Replaying the original execution left exactly one downstream ticket.
- The 103-case held-out set ran across all three strategies, with an expected decision, execution result, and effect assertion in every run. Results are published as generated JSON. [Machine-readable evaluation](../backend/app/governance/heldout-results.json)

## Local performance

Windows 11 laptop, Intel i5-10300H (four cores, eight logical processors), 8 GB RAM and Python 3.12.10. The gateway benchmark used file-backed SQLite and an in-process ASGI client with six concurrent workers. The separate recovery sample used a PostgreSQL gateway and independent SQLite ticket service over loopback HTTP. This is local pilot evidence.

| Operation | N | Median | P95 |
|---|---:|---:|---:|
| Policy evaluation | 2,500 | 0.005 ms | 0.005 ms |
| Gateway single request with database commit | 250 | 24.145 ms | 35.075 ms |
| Review endpoint processing | 250 | 23.236 ms | 32.379 ms |
| MCP read execution | 12 | 50.074 ms | 1,237.602 ms |
| Concurrent gateway proposal | 250 | 45.692 ms | 463.137 ms |

The concurrent phase completed 39.6 proposals/s. The run stored 1,814 audit rows with 93,018 JSON payload bytes in a database occupying 1,298,432 bytes. The single real timeout sample returned a pending outcome after 1,322.28 ms and reconciled the receipt in 611.82 ms. Neither number is human review time. The MCP P95 is the slowest observed sample for 12 reads.

```sh
cd backend
python -m app.governance.benchmark --requests 250 --concurrency 6 --output ../docs/v21-benchmark.json
python -m app.governance.heldout --output app/governance/heldout-results.json
```

Run `python scripts/run_isolated_governance.py --timeout-recovery` from the checkout for the browser recovery test. See the [developer quickstart](V21_DEVELOPER_QUICKSTART.md). [Performance JSON](v21-benchmark.json) · [Recovery JSON](v21-recovery.json)

## Known limits

Only the four registered pilot tools are enforced, with a single fictional ticket-writing scenario. The independent sandbox uses loopback or a private Compose network with an isolated key and SQLite ticket storage. Real ticketing connectors, production identity, distributed availability, formal compliance, individual reviewer assignment and population-level study conclusions are outside this run. The reviewer inbox lists eligible work within the organization. Reconciliation retries are explicit and use the same action identity. A revoked or expired authorization prevents a new dispatch, but a receipt lookup can still confirm a side effect already committed by an authorized dispatch. Human study observations and realized savings are **N/A**.
