# Five-minute developer quickstart

Allow extra time for the first image build. No paid model or cloud service is needed. Use a short-lived credential from a fresh local organization. The checkout already contains the SDK.

```sh
docker compose -f docker-compose.pilot.yml up --build -d --wait
docker compose -f docker-compose.pilot.yml exec api python -m app.governance.seed --slug team-ci
python -m pip install ./sdk
```

Set `AGENTSHIELD_AGENT_TOKEN` to the issued agent token. On PowerShell use `$env:AGENTSHIELD_AGENT_TOKEN = 'your-issued-token'`. Sign in as the issued reviewer in [the governance dashboard](http://127.0.0.1:3000/governance). To register a separate assistant, sign in as the admin and open **Developer → Agents**. Choose only the tools it needs. In **Policies**, load the latest version as a draft, add a narrowly scoped rule, then publish. Publishing puts all old approvals through the existing version check at execution.

## Four runnable paths

- **Plain Python** uses the gateway client. Run `python sdk/examples/enterprise_gateway.py` for a permitted read, add `--propose` for an approval request, and use `--resume ACTION_ID` after review.
- **OpenAI-compatible tool calls** use the SDK parser and gateway proxies. Run `python sdk/examples/enterprise_gateway.py --mode openai` to dispatch a deterministic tool envelope without a live model.
- **LangGraph** uses the Compose-installed SDK. Run `docker compose -f docker-compose.pilot.yml exec -e AGENTSHIELD_AGENT_TOKEN api python -m app.governance.demo --wrong-queue`. Request a correction through the inbox, then run the same command with `--resubmit ACTION_ID --queue ops`, approve the revised action and run `--resume NEW_ACTION_ID`.
- **MCP** uses a local stdio process. After `python -m pip install -r backend/requirements-pilot.txt`, configure your MCP host to start `python -m agentshield_mcp_ci.pilot`. Set `AGENTSHIELD_AGENT_TOKEN` in the host’s environment. List tools, call `get_test_summary` with run ID 9002, and use the proposed action ID to check or execute the ticket. The existing read-only integration remains available as `python -m agentshield_mcp_ci`.

Use `--url` for a different loopback port with the demo or SDK example. For MCP set `AGENTSHIELD_GATEWAY_URL` instead.

## Errors and safe retries

Keep your workflow ID across steps. Generate a request UUID before submitting and retain it. If that submit response is lost, retry the same contents with the same request ID. `GatewayError.status`, `code` and `retryable` distinguish contract/authorization failures from retryable transport or service conditions. A retryable flag is an invitation to check the operation state. It is not permission to create a new proposal or repeat a write.

A write with HTTP 202 is awaiting a receipt. Run the demo with `--reconcile ACTION_ID` or call `GatewayClient.reconcile(action_id)` to read it. If the receipt is absent and you choose to retry, use `--retry-dispatch` with `--reconcile` or `retry=True`. The gateway reuses the same downstream idempotency key and checks that authorization is still valid. A retry after a confirmed terminal failure is a fresh, linked proposal and may require review again. Use the same normalized arguments for that retry. Use a changed proposal only after the reviewer has requested changes.

Do not hand the assistant a direct ticket-service credential or expose raw tool handles. The examples protect the integrated calls and do not intercept arbitrary process activity or live ticket systems. The requester cannot choose a downstream URL. Only Compose’s internal ticketing network or a configured loopback sandbox is supported.

## Verify the full flow

From the checkout run:

```sh
python -m pip install -r backend/requirements-pilot.txt playwright==1.57.0
python -m playwright install chromium
npm --prefix frontend ci
python scripts/run_isolated_governance.py --timeout-recovery --screenshots evidence
```

The runner starts clean gateway and ticket stores, confirms both migrations and the independent receipt, and validates the UI and backend records. Set `PILOT_E2E_DATABASE_URL` to a **dedicated disposable PostgreSQL test database** to repeat the run against PostgreSQL. Screenshots are written only after the checks pass.
