# AgentShield V2 verification

## Local evidence

| Check | Result |
|---|---|
| Baseline SDK, MCP, stress selection | 189 passed on Python 3.12.10 before implementation |
| Baseline legacy backend | 46 passed |
| V2 legacy backend and governance on SQLite | 56 passed, including 10 governance tests |
| V2 governance on PostgreSQL 16 | 10 passed |
| V2 SDK, MCP and stress selection | 189 passed |
| Database migrations | SQLite and PostgreSQL reached `0002_governance_pilot`. Alembic reported no schema drift on either. |
| Docker Compose | API, UI and PostgreSQL started with loopback-bound UI and API. Chromium completed the same approval workflow against Compose PostgreSQL. |
| Production frontend build | Next.js build passed with lint and TypeScript checks. |
| Guarded MCP stdio adapter | Discovered governed tools and executed a sanitized fixture read through a real subprocess. |
| Browser | Chromium verified login, pending request, authorized mock execution, audit, filtered analytics, experiment results and mobile layout |
| Paired comparative scenario runner | 36 synthetic scenario-strategy runs; no human participation |

[Baseline report](V2_BASELINE_VERIFICATION.md) · [Benchmark data](benchmark-results.json) · [Experiment results](EXPERIMENT_RESULTS.md)

The tests covered tenant isolation, wrong principal types, unauthorized tools, owner separation, expired agent credentials, replay, changed arguments, simultaneous approvals and executions, missing and conflicting policies, version revocation, expired approval, escalation, audit persistence failure, append-only controls, and redaction. The persistence failure test forced a write error after mock ticket insertion and confirmed no ticket was committed. A subsequent valid call completed exactly once.

## Screenshots

The following images are real Chromium captures from a running local API and dashboard using a fixture-only organization and an automated browser review.

- [Governance overview and executed mock ticket](images/v2-overview.png)
- [Pending approval with fixture CI evidence](images/v2-approval-inbox.png)
- [Persisted approval analytics](images/v2-analytics.png)
- [Comparative experiments](images/v2-experiments.png)

## Performance

One local Windows run used Python 3.12.10 and an Intel Core i5-10300H, 4 cores and 8 logical processors, and 8 GB of RAM. FastAPI was exercised in-process through TestClient, using file-backed SQLite, a single tenant and four workers for the concurrent phase. It includes local framework and test transport overhead and omits WAN costs and actual reviewer waiting.

| Operation | N | Median | P95 |
|---|---:|---:|---:|
| Policy classification | 800 | 0.011 ms | 0.012 ms |
| Gateway proposal | 80 | 32.292 ms | 46.907 ms |
| Review processing | 80 | 30.583 ms | 47.299 ms |
| MCP read execution | 12 | 65.346 ms | 1310.677 ms |
| Concurrent gateway proposal | 80 | 62.843 ms | 241.614 ms |

Throughput was 38.3 requests/s for the concurrent proposal batch. The benchmark persisted 624 audit events, with 31,498 bytes in JSON data columns (50.5 bytes/event). The entire database occupied 569,344 bytes including schema, indexes, action rows and audit metadata. The figures describe this run and workload. The MCP P95 is the slowest sample when n=12, which includes cold-start and local contention. PostgreSQL capacity, long-running recovery, memory and production workloads remain outside this benchmark.

Reproduce with `python -m app.governance.benchmark --requests 80 --concurrency 4` from `backend`. See [the runbook](OPERATIONS_RUNBOOK.md) for reproduction and failure handling.
