# Business case

The initial buyer is an enterprise IT operations or AI deployment leader with a security partner and existing CI triage backlog. The first users are workflow owners, security engineers and approval reviewers. They need agents to handle repeatable work while keeping sensitive changes subject to human control and producing evidence about which review gates are worthwhile.

Application-specific callbacks can ask for confirmation. AgentShield also returns a tenant-scoped decision, authenticates the reviewer, binds approval to exact typed arguments, rechecks current policy, persists the execution outcome and produces a comparable trace. The benefit is shared governance across supported paths and an evidence base for removing low-value approvals.

## Hypothetical workload

With 10,000 monthly eligible requests, a two-minute average active review and a $60/hour loaded rate, manual review of all 10,000 takes about 333 hours and $20,000. If a risk-based policy routes 30% to review, it takes 100 hours and $6,000 at the same per-review cost. If context reduces active review time to 1.5 minutes at the same 30% rate, the modeled workload becomes 75 hours and $4,500. These inputs are illustrative. No customer savings or time reductions have been observed.

```text
expected reviews = requests × review rate
reviewer hours = expected reviews × active minutes per review ÷ 60
estimated labor cost = reviewer hours × loaded hourly rate
```

The dashboard calculator accepts all four assumptions. An investment model should also include integration, on-call ownership, policy review, training and the expected cost of errors or delays. A lower review count is valuable only if screen-outs remain acceptable and task completion holds.

## Adoption and integration

Approval ownership must already be clear. Dedicated queues need staffing during incident windows, change procedures and a fallback for unreliable integrations. Connector owners need authority to move protected credentials out of agents and constrain the downstream account. Deployment requires identity provisioning, auditing and retention decisions, input schemas, tested capacity and a controlled rollback path. A live pilot needs agreeing stakeholders, a representative labeled sample, downstream side-effect reconciliation and independent security review.
