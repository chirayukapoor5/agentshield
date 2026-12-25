# Threat model and control traceability

## Assets and boundary

The pilot handles agent credentials, user bearer sessions, tenant policy and approval records, sanitized CI evidence and mock tickets. The trusted boundary includes FastAPI, its configured local database and the internal MCP fixture server. Agent inputs, model tool envelopes and reviewer decisions are validated at the gateway. The legacy scanner and external processes are outside enterprise enforcement. The mock connector has no public mutation endpoint. Agents receive no database or ticket-system credential.

A datastore administrator, compromised gateway host or process with database credentials can bypass application controls. The database triggers deter ordinary update, deletion and PostgreSQL truncation. They do not prove immutability against owners with DDL permissions. Runs on actual data need restricted DB roles, TLS and enterprise identity lifecycle controls, data retention and an external integrity strategy. Credential theft before expiration, colluding reviewers, policy misconfiguration, denial of service and actions outside the monitored path remain material threats.

## Reference mapping

| Control or evidence | Agentic OWASP mapping | NIST AI RMF function | Verification |
|---|---|---|---|
| Tool schemas, registry, exact decoded arguments and default deny | ASI01 Agent Goal Hijack, ASI02 Tool Misuse | MAP, MANAGE | Unknown scope, extra input and changed arguments denied |
| Agent credential lifecycle, tenant and user role checks, separated owner and reviewer | ASI03 Identity and Privilege Abuse | GOVERN, MANAGE | Wrong bearer, cross-tenant access, owner review and expired credential tests |
| Authorization recheck, replay protection, resource deduplication and transaction rollback | ASI02 Tool Misuse, ASI08 Cascading Failures | MEASURE, MANAGE | Parallel approvals/executions, policy revocation and storage fault tests |
| Explainable context, deadlines and signed-in review actions | ASI09 Human-Agent Trust Exploitation | GOVERN, MAP, MEASURE | Context-aware comparison with fixed scripted reviewers |
| Pseudonymous event records and controlled pilot action outcomes | ASI10 Rogue Agents | MEASURE, MANAGE | Persisted request-to-execution trail and append-only trigger tests |

The mapping is a design reference. The test corpus is limited to the supported integrations and does not establish formal compliance or general prompt-injection immunity.

[OWASP Top 10 for Agentic Applications](https://genai.owasp.org/resource/owasp-top-10-for-agentic-applications-for-2026/) · [NIST AI RMF 1.0](https://doi.org/10.6028/NIST.AI.100-1)
