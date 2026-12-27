# Evidence-driven incident pilot

A Checkout software check fails. The agent reads the CI report, retrieves the current company records, and proposes a ticket. An employee checks the assigned team and priority, asks for a correction, and approves the revised ticket. The dashboard shows an independent receipt and an audit history.

```mermaid
flowchart LR
  CI["Offline CI MCP fixture"] --> Agent["Scoped agent"]
  Agent --> Gateway["AgentShield API and deterministic policy"]
  Gateway --> Avy["Avyentra authorized evidence API"]
  Gateway --> DB["Policy versions, immutable proposals and audit"]
  Reviewer["Employee approval inbox"] --> Gateway
  Gateway --> Dispatch["Dispatch journal and freshness recheck"]
  Dispatch --> Tickets["Private ticket sandbox and receipt store"]
  Tickets --> Confirm["Independent receipt lookup"]
  Confirm --> DB
```

AgentShield can govern its existing tools and ticket sandbox independently. The Avyentra integration is opt-in for one administratively mapped organization in this pilot. Avyentra uses its own tenant-bound reader capability. The separate ticket credential stays inside the gateway and ticket sandbox.

## Launch on a laptop

Clone the two existing branches as siblings. From the AgentShield checkout, set `AVYENTRA_CONTEXT` to the Avyentra checkout (defaults to `../avyentra`). Use a free local Docker Desktop or Docker Engine with Compose. The demo builds two independent apps, a browser dashboard, and a private ticket sandbox with PostgreSQL for governance. Reserve roughly 4 GiB for Docker on an 8 GiB laptop. There is no model download or paid dependency for this demo.

```powershell
$env:AVYENTRA_CONTEXT = '../avyentra'
docker compose -p incident-evidence -f docker-compose.pilot.yml -f docker-compose.incident.yml up -d --build --wait
docker compose -p incident-evidence -f docker-compose.pilot.yml -f docker-compose.incident.yml exec api python -m app.governance.seed --slug local-evidence
```

Use the reported reviewer account and the local password you set. Save the issued agent token privately in the current terminal as `$env:AGENTSHIELD_AGENT_TOKEN`. Seeding registers the fictional agent with scopes for the three CI tools and ticket creation. You can also register a separate agent under **Developer → Agents** as the seeded admin. The admin and reviewer use separate identities.

## Follow one incident

1. Request an investigation and deliberately propose the wrong department.

   ```powershell
   docker compose -p incident-evidence -f docker-compose.pilot.yml -f docker-compose.incident.yml exec -e AGENTSHIELD_AGENT_TOKEN api python -m app.governance.demo --with-evidence --wrong-queue
   ```

2. Open the approval inbox at `http://127.0.0.1:3000/governance` as the reviewer. Select **Load evidence**. The ownership record names IT Operations and the severity criteria say this preproduction failure is routine. Select **Request changes** and **Wrong team**.
3. Resubmit with the action ID from step 1. In PowerShell, replace the example ID with the displayed action ID.

   ```powershell
   docker compose -p incident-evidence -f docker-compose.pilot.yml -f docker-compose.incident.yml exec -e AGENTSHIELD_AGENT_TOKEN api python -m app.governance.demo --with-evidence --resubmit ACTION_ID --queue ops
   ```

4. Refresh the inbox, load the revised evidence, and approve. Use the revised action ID to execute.

   ```powershell
   docker compose -p incident-evidence -f docker-compose.pilot.yml -f docker-compose.incident.yml exec -e AGENTSHIELD_AGENT_TOKEN api python -m app.governance.demo --resume REVISED_ACTION_ID
   ```

5. Inspect the returned ticket and receipt IDs. **Overview** shows the independent receipt. In the **Manager** view, open **Audit history** and filter by the workflow ID. The audit includes evidence selection, the decision, review, freshness recheck, dispatch and receipt verification.

The guided demo is a deterministic LangGraph fixture agent. The separate [benchmark protocol](../evaluation/incidents/PROTOCOL.md) describes the local-model experiment.

## See a write blocked

Withhold the ownership record from the service reader in the disposable demo workspace. Run the evidence-guided command again without the wrong-queue flag. The bundle reports unavailable ownership, and AgentShield denies the proposal. An execution attempt cannot produce a receipt. The previous historical demonstration ticket remains visible.

```powershell
docker compose -p incident-evidence -f docker-compose.pilot.yml -f docker-compose.incident.yml exec avyentra python -m app.knowledge.incident_seed --withhold-ownership
docker compose -p incident-evidence -f docker-compose.pilot.yml -f docker-compose.incident.yml exec -e AGENTSHIELD_AGENT_TOKEN api python -m app.governance.demo --with-evidence
```

Use a fresh Compose project name for a new independent demonstration. To stop the current project while retaining its audit records and fixtures, run the same Compose command with `stop`. The two services retain their separate startup instructions. [AgentShield deployment](deployment.md) · [Avyentra repository](https://github.com/chirayukapoor5/Avyentra-AI-Powered-Enterprise-Platform)

To renew the Avyentra reader credential on an existing demo, run a one-off initializer. This preserves current document visibility and revokes the credential it replaces.

```powershell
docker compose -p incident-evidence -f docker-compose.pilot.yml -f docker-compose.incident.yml run --rm --no-deps evidence-init python -m app.knowledge.incident_seed --key-file /evidence-key/reader.key --rotate-reader
```

## Integrate a client

Agent credentials call `POST /api/v2/governance/incident-evidence` with `run_id` and `workflow_id`. The gateway requires the authorized CI summary read and chooses the Checkout categories server-side. Include the returned `snapshot` as `evidence_snapshot` on `POST /actions`. A separate reviewer opens `GET /approvals/{id}/evidence` and submits its `binding` as `evidence_binding` with their approval. Existing resume and reconcile APIs are unchanged. `GET /events` ties the references, decisions, approval and receipt together with the workflow ID. [AgentShield OpenAPI](contracts/incident-openapi.json)

Operator configuration names a local tenant slug, the expected Avyentra workspace, the Avyentra origin, and a mounted file containing the reader capability. Set all four values for the evidence connector, and check that the slug matches the seeded tenant. Evidence-bound ticket proposals require both the read policy and write policy. A reviewer can reject a request or request changes while the evidence source is unavailable. If the evidence changes, resubmit with a new snapshot and obtain a fresh approval, even when the ticket fields are unchanged. An ambiguous timeout uses the existing receipt lookup. Retry only with the same dispatch identity and live authorization and evidence. [Threat model](INCIDENT_THREAT_MODEL.md) · [Existing CI MCP contract](contracts/ci-mcp-tools.json)
