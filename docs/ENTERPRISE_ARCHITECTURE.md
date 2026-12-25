# Enterprise architecture

```mermaid
flowchart TD
    G[Offline LangGraph CI triage] --> S[Guard SDK and OpenAI tool-call parser]
    M[Local MCP host] --> C[Gateway client]
    S --> C
    C -->|Scoped agent bearer| A[FastAPI governance API]
    W[Next.js governance workspace] -->|User JWT| A
    A --> I[Tenant, user role and agent scope]
    I --> P[Versioned deterministic policy]
    P -->|DENY| E[Append-only event trail]
    P -->|REQUIRE APPROVAL| R[Persistent inbox]
    W --> R
    R -->|Approved action ID and bound arguments| X[Execution-time authorization]
    P -->|ALLOW| X
    X --> F[Read-only MCP fixture CI]
    X --> T[Isolated ticket table]
    X --> E
    T --> DB[(SQLite or PostgreSQL)]
    E --> DB
    R --> DB
    DB --> N[Approval intelligence queries]
    N --> W
```

The V2 API lives under `/api/v2/governance` in the existing FastAPI app. The legacy scanner, SDK local-policy behavior and standalone MCP demo retain their existing entry points. The existing user login issues the human JWT. Explicit membership adds tenant-bound admin, reviewer or observer permissions. Scoped opaque agent credentials authenticate distinct machine principals.

The gateway pins each proposal to its exact normalized arguments, tool, tenant, agent and policy version. The action UUID is the correlation ID. The workflow UUID groups CI reads and ticket proposals. Writes are serialized by tenant row on PostgreSQL and a database writer transaction on SQLite. Within the transaction, an execution attempts the tool, records its outcome and consumes the action together. A nested transaction isolates controlled tool failure. The mock ticket table also enforces one ticket per CI run per organization.

The CI adapter connects to the existing MCP server using a protocol client backed by existing synthetic fixtures. The agent has no ticketing or database credential, and protected writes exist only inside the gateway process. The mock behind the gateway shares the transaction. A production connector would need target-side access restrictions, idempotency and recovery across an independent system before this guarantee can be extended.

The frontend uses the same FastAPI login with an in-memory bearer token. Policy, inbox, audit and analytics are tenant reads. A scheduler reconciles expiration and routing to admin; it can be disabled or replaced by an explicit reconcile call. Notifications are local inbox indicators.
