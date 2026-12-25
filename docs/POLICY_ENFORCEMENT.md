# Policy enforcement and approvals

An administrator publishes a complete immutable version of an organization policy. The highest version is authoritative. When it is missing, expires or is revoked, requests default to denial. Rollback means publishing a new version. Policy administration resolves resource and principal references only within the organization.

1. Authenticate a time-limited, active agent and check its owner and organization. The gateway derives identity from credentials.
2. Require a registered tool, its explicit agent scope, and arguments passing the tool's strict schema. The caller cannot supply destination, reversibility or classification as policy facts.
3. Match rules against tool, data class, destination, protected resource, agent ID, owner ID and tool side effects. Optional predicates narrow a rule.
4. Sort by effect severity (DENY, REQUIRE_APPROVAL, ALLOW), then descending numeric priority, then ascending stable rule ID. Missing matches deny. A restrictive rule wins over a higher-priority permissive rule.
5. Apply the mandatory review floor to restricted operations. Manual mode additionally reviews each eligible state-changing operation. Context-aware mode uses the risk-based routing and enriches the review with fixture evidence.
6. On execution, verify tenant, agent, normalized argument fingerprint, state, deadline and current policy version. Re-evaluate the exact operation. Revocation or replacement invalidates the previously issued action.

Pending actions accept approve, reject or request changes. Owners cannot review their own registered agents. Once escalated, a request requires an administrator. A revised action references its original, changes the argument fingerprint and undergoes a fresh decision. Approved actions can expire before use. Cancellation, rejected reviews and change requests grant no execution authority. Controlled tool failure consumes the attempt; an explicit linked retry can request a new authorization for the unchanged action. A repeated submission with the same request ID returns the existing action if its inputs match. A replayed execution or changed request is rejected.

Roles are provisioned by an operator and managed by an admin within the tenant. Agent registration issues a token once, stores only a digest, and limits tool scope and lifetime. Revocation disables the principal. For replacement, register a new principal and revoke the old one.
