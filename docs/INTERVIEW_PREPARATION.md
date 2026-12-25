# AgentShield V2 interview preparation

## Architecture and implementation

1. **What changed from V1?** V1 wrapped local tools and used a callback. V2 adds tenant-scoped policy evaluation, persistent approvals, controlled execution and event-based metrics.
2. **Why reuse the repository?** The existing Guard SDK validates tool envelopes, MCP already supplies bounded CI evidence, and FastAPI and Next.js provide established entry points.
3. **What is the trust boundary?** It covers the gateway, local database and internal CI fixture adapter. The protected mock write only exists inside the gateway.
4. **How does LangGraph integrate?** A deterministic graph finds failed CI, retrieves sanitized fixture evidence, then calls the guarded incident proposal through the SDK.
5. **How are OpenAI-style tool calls supported?** The SDK dispatcher validates the envelope and argument JSON and invokes only registered gateway proxies.
6. **What MCP modes exist?** The standalone read-only CI server remains available. The pilot also uses an internal fixture MCP client and can expose governed tools over local stdio.
7. **What does PostgreSQL add?** Tenant-row locking and concurrent writes across tenants. SQLite provides a portable laptop profile with a single writer.
8. **Why store policy versions?** They make decisions explainable and make a published change invalidate earlier authorizations. Rollback publishes a new version.
9. **How is the right policy chosen?** The highest tenant version is authoritative. Within it, deny wins, then require-review, then allow. Priority and stable rule ID break ties.
10. **How is risk computed?** The gateway matches tool and context derived from typed arguments, scoped identity and known destination and side effects. Restricted actions always need review.
11. **How are agents authenticated?** They send a time-limited opaque bearer token. Only the digest persists, along with tool scope, tenant and an active owner.
12. **How are users authorized?** Existing JWT authentication identifies the user. An organization-bound membership role provides explicit governance authority.
13. **How is a duplicate detected?** Request IDs deduplicate proposals per tenant and agent. The database uniquely limits tickets to one per fixture run per tenant.
14. **How are changed arguments detected?** Execution recalculates the canonical tool-and-arguments fingerprint and compares it to the authorized record.
15. **How are requested revisions modeled?** A changed proposal links to its parent, is evaluated again and requires its own authorization when applicable.
16. **How does approval expiry work?** Execution compares the deadline immediately. A small reconciler records expired requests and promotes escalated requests to the admin inbox.
17. **What happens when an agent credential is revoked?** The gateway rejects future use of that principal, including execution of already approved proposals.
18. **How do simultaneous approvals behave?** Tenant locking serializes transitions. One eligible reviewer wins; others receive a conflict.
19. **How do simultaneous executions behave?** The action state and ticket uniqueness limit effects. The first successful execution consumes the action.
20. **How does an audit failure affect execution?** A storage error rolls back the transaction containing the local ticket, terminal action state and result event.
21. **What data do audit events contain?** Correlation IDs, workflow IDs, tenant, pseudonymous actors, agent, policy version, timing and allowlisted explanation or result identifiers.
22. **Is audit storage tamper-proof?** Database triggers protect standard row modifications and PostgreSQL truncation. An administrator with DDL permissions can change those controls.
23. **Why avoid raw prompts and arguments?** Prompt contents can contain confidential material. The contract stores only canonical, typed pilot fields and redacted reason codes.
24. **What do performance numbers include?** Policy-only execution and ASGI request processing through a local SQLite database. Review endpoint latency excludes human wait.
25. **How do you recover after an uncertain response?** Query action status and audit first. An already committed execution cannot execute again. A controlled failure can use a fresh linked retry.

## Outcomes and evaluation

26. **Who is the buyer?** An enterprise IT operations or AI deployment leader who owns an agent-enabled process and needs auditable control over sensitive actions.
27. **What does it do better than an approval callback?** It measures the full chain from policy decision through authenticated review and actual execution across registered integrations.
28. **What is unchanged approval rate?** Approvals without a linked revised action divided by observed reviewer decisions in the cohort.
29. **Are all rejections meaningful interventions?** A rejection is a decision. A meaningful intervention needs independent evidence that it avoided or corrected a bad outcome.
30. **How do you distinguish deliberate bypass from agent error?** Gateway telemetry records early, expired, replayed and changed attempts as indicators. Intent requires separate investigation.
31. **What did the comparison find?** Risk-based strategies opened 11 reviews versus 12 for manual, and all completed four legitimate tasks. Context-aware scripted review avoided one wrong-queue write.
32. **How much real reviewer time was saved?** The fixture comparison did not collect human review time. It measured review counts. The workload calculator models effort at explicit assumptions.
33. **What were the experiment's main limitations?** Twelve fixed cases per arm, scripted reviewers, fictional CI evidence and one isolated mock destination.
34. **What evidence would justify a wider pilot?** Independent downstream reconciliation, stable task completion, measured reviewer effort, adjudicated false blocks and security sign-off on credentials and data retention.
35. **What should a regulated customer ask next?** How SSO, tenant provisioning, external audit retention, least-privilege connector accounts and incident response are verified in its own operating environment.
36. **What stays consistent across approval strategies?** Tool permissions, tenant rules, the mandatory review floor, argument binding, expiration and single-use constraints.
