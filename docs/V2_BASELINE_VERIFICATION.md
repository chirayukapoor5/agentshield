# AgentShield V2 baseline

Base commit `09e1707d6a54600d270b7b8fc8a48adb88f31c63` on `origin/main`. The previous local checkout on `feature/mcp-main-promotion` and the fresh main checkout both had clean working trees. The V2 branch starts from main, which includes the promotion.

| Component | Baseline finding |
|---|---|
| Guard SDK | Local allowlists and approval callbacks wrap registered handlers. The dispatcher validates OpenAI-compatible tool calls and the LangGraph adapter wraps structured tools. The SDK has no backend decision or approval protocol. |
| MCP CI | Separate typed read-only MCP process. Its guard protects four tools, and it supports fixture and GitHub metadata modes. Report ingestion uses bounded, sanitized local reports. |
| FastAPI and auth | Organization-scoped password login and expiring JWTs. Users have no governance role. Legacy agent CRUD stores credentials without an enforcement endpoint. |
| Policy and approvals | The legacy policy API stores dry-run configurations. The module named policy engine contains report code. Approval callbacks have no persisted identity, lifecycle, or exact-action binding. |
| PostgreSQL and Alembic | Compose intends to use PostgreSQL. The prototype also creates tables and a known demo admin at import time. The first migration uses runtime models. |
| Next.js | Existing page presents the scanner workflow and public proof material. No dedicated enterprise approval inbox or real approval metrics. |
| Tests and CI | Backend tests cover auth and owned scanning. SDK tests cover guard, adapters, anomaly telemetry and offline examples. MCP tests cover models, boundary checks, sanitization and protocol. Existing workflows cover SDK, MCP, and a pinned standalone Pages showcase. |

Public showcase returned HTTP 200. The main-branch SDK and MCP jobs at the base commit succeeded ([SDK](https://github.com/chirayukapoor5/agentshield/actions/runs/43580425485), [MCP](https://github.com/chirayukapoor5/agentshield/actions/runs/43580425464)). Local reproduction commands and outcomes are recorded below.


## Local reproduction

- Windows, Python 3.12.10, clean main source. The SDK, MCP tests and main stress test selection passed together, 189 tests. The standalone offline MCP demo completed and returned fixture labels.
- Legacy backend suite passed, 46 tests. Legacy migrations completed on both a local SQLite file and a PostgreSQL 16 container.
- A clean npm install and production Next.js build passed on the original lockfile. npm flagged the original Next.js version for an advisory.
- Probe of the pinned public deployment returned HTTP 200. This was an availability check. The baseline main-branch CI links above provide separate hosted evidence.

Commands from the repository root, using separate Python environments for the original conflicting backend and MCP requirements.

```sh
python -m pip install ./sdk './sdk[langgraph]' './integrations/mcp_ci[test]' scikit-learn
python -m pytest -q sdk/tests integrations/mcp_ci/tests tests
python integrations/mcp_ci/examples/ci_triage_demo.py --offline
cd backend
python -m pip install -r requirements.txt
python -m pytest -q
python -m alembic upgrade head
cd ../frontend
npm ci
npm run build
```
