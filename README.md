# AgentShield

**Check what an AI agent is allowed to do before it acts.**

AgentShield sits between an AI agent and the systems it uses. When the AI asks to do something, AgentShield checks the agent's identity, its permissions, and the details of the request. The rules can allow the action, block it, or send it to a person for approval.

## Example: An AI wants to open a support ticket

A software test fails and an AI proposes a ticket. AgentShield checks whether the AI has permission to create tickets. If the AI only has permission to read test reports, the request stops there. If a person needs to approve the ticket, AgentShield holds it until that person makes a decision.

Approval covers the exact ticket the person reviewed. If the AI changes the assigned team, the revised ticket needs a new review. After an approved action runs, AgentShield checks the receipt and records what happened.

## See it in the Checkout demo

These screenshots come from the local Docker pilot with fictional test results and an isolated ticket system.

### 1. Review the request

![AgentShield approval inbox showing an Information Security proposal and Avyentra evidence naming IT Operations](docs/images/incident-review.png)

The AI proposes sending the ticket to **Information Security**. The reviewer selects **Load evidence** and sees the Avyentra record naming **IT Operations** as the owner. The reviewer asks for a correction, then checks and approves the revised ticket.

### 2. Check that the ticket was created

![AgentShield overview showing a Routine ticket in the ops queue and its receipt ID](docs/images/incident-ticket.png)

In **Overview → Recent mock incidents**, the ticket appears in the `ops` queue, which belongs to IT Operations. The **Receipt ID** comes from the ticket sandbox and confirms that the ticket was created.

### 3. Find out why a request was blocked

![AgentShield audit history showing that missing ownership evidence led to a denied action](docs/images/incident-blocked-write.png)

In a second attempt, the Checkout ownership record is unavailable. **Audit history** shows that evidence was unavailable, policy denied the request, and the execution attempt was blocked. The ticket sandbox produced no new ticket or receipt.

## Where Avyentra fits

AgentShield can check permissions, handle approvals, and log results on its own. Add Avyentra when an action needs support from company records. Avyentra finds the team and urgency rules. AgentShield shows them to the reviewer, rechecks them before execution, and makes its own decision about whether the action can proceed. [Avyentra repository](https://github.com/chirayukapoor5/Avyentra-AI-Powered-Enterprise-Platform)

## Try it locally

### Practice in the browser

From the AgentShield checkout, use Node.js 22 to start the dashboard.

```sh
cd frontend
npm ci
npm run dev -- --hostname 127.0.0.1
```

Open the [guided simulation](http://127.0.0.1:3000/governance/demo). You can practice correcting a ticket's assigned team or blocking a repeat request. The simulation uses fictional records and runs without signing in. The Docker walkthrough below shows the Checkout evidence and ticket receipt.

### Enterprise governance pilot

Use the [standalone Docker setup](PROJECT_REFERENCE.md#start-the-postgresql-pilot) to try AgentShield with its own ticket sandbox. Use the [Checkout Docker walkthrough](docs/EVIDENCE_INCIDENT_DEMO.md) to run both products and inspect a receipt from the isolated ticket service.

## Project reference

- [Architecture](docs/ENTERPRISE_ARCHITECTURE.md) and [policy checks](docs/POLICY_ENFORCEMENT.md)
- [Checkout benchmark](docs/INCIDENT_BENCHMARK.md), [verification](docs/INCIDENT_VERIFICATION.md), and [security design](docs/INCIDENT_THREAT_MODEL.md)
- [Python SDK](sdk/README.md), [MCP tools for CI](docs/MCP_CI_INTEGRATION.md), and [earlier demos, results, and scanner setup](PROJECT_REFERENCE.md)
- [MIT license](LICENSE)
