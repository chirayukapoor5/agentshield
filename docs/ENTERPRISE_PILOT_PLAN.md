# Enterprise pilot plan

Start with one CI triage workflow, two explicit reviewer roles and one isolated ticket queue. The local pilot is a candidate for supervised evaluation. Expand the enforcement boundary only after the target connector proves permission separation, outcome reconciliation, external idempotency and recovery.

| Stage | Activity | Evidence to advance |
|---|---|---|
| Lab | Reproduce documented tests, experiments and mock end-to-end demo | Permission, isolation, replay and rollback controls pass. Verify event and ticket counts from the fixtures. |
| Shadow | Evaluate approved read-only traffic and capture eligible ticket proposals without writes | Policy reviewers agree on classifications. Spot-check denied legitimate work and measure queue load. Obtain consent before collecting individual reviewer measurements. |
| Limited writing | Small opt-in group, sandbox ticket organization and scoped gateway-only downstream credential | Reconcile every write to an authorized action. Measure identified interventions, active reviewer effort, latency and corrected recommendations. |
| Decision | Compare manual and risk-based operation on the agreed task mix | Keep automatic writes only if task completion and safety remain acceptable, with agreed escalation and rollback ownership. |

Set sample size, error tolerance, latency trade-off and review staffing with the pilot sponsor before collecting data. Record confidence intervals only if the sampling design supports inference. Capture reviewer task scores as separate, consented study records. Pause writes after any unaccounted side effect, cross-tenant exposure, inconsistent audit trail or unavailable enforcement. Return to manual handling by revoking write scope or policy and rotating the downstream account.
