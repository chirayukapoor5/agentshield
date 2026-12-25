# Approval intelligence metrics

This page records the original V2 definitions. The [V2.1 request and workflow metrics](V21_METRICS.md) correct lineage and follow-up handling.

The dashboard aggregates persisted events inside the signed-in organization. Date filters use a half-open UTC window. Agent, workflow, risk and policy version filters apply before aggregation. Joined outcomes must also be in the selected window. The dashboard returns N/A when the denominator or independent label is missing and asks for narrower filters above 25,000 events. The pilot dataset uses fictional CI runs and mock tickets.

| Metric | Numerator or value | Denominator, exclusions and limitations |
|---|---|---|
| Unchanged approval | Approve decisions without a parent action | Recorded decisions for approval requests in the selected cohort. A parent-linked approval includes revisions/retries. |
| Rejection | Reject decisions | Observed decisions in the cohort. Changes requests are a separate response. |
| Modification | Distinct original requests with a linked changed proposal | Created approval requests. Change requests without a submitted revision do not count as modifications. |
| Timeout | Distinct requests expired in pending state | Created approval requests. Approved but unused authorization and cancellations are excluded. Open requests are censored and remain in this cohort denominator. |
| Approval frequency by risk | Approvals opened in each final risk category | Proposals in the same risk category. Review classification partly encodes the approval policy, so this is not an independent prevalence estimate. |
| Median and P95 approval latency | Median and nearest-rank P95 of seconds from creation to reviewer decision | Returned decisions only. Escalations retain the original creation time. Measures queue and decision delay. |
| Total reviewer time | Sum of submitted active-review seconds | All selected decisions must have effort reports. Self-reported effort can be biased. Coverage is displayed. |
| Workflow completion time | Median time from first observed proposal to first successful mock ticket | Completed, eligible ticket workflows in the selected events. Ongoing and filtered-out outcomes are excluded. |
| Bottlenecks | Median decision wait and count by agent | Cohort decisions with matched approvals. Queue or team ownership is not inferred. |
| Meaningful intervention | Review prevents or corrects a labelled undesirable operation | Labelled review decisions in the comparative experiment. Dashboard N/A without outcome adjudication. |
| Blocked unauthorized actions | Persisted policy denials, broken down by reason in audit | Counts policy blocks. They may include invalid requests or missing configuration and do not establish malicious intent. |
| Incorrectly blocked legitimate actions | Labelled legitimate cases incorrectly denied | Labelled legitimate opportunities. Dashboard N/A without ground truth. |
| Unauthorized execution | Successful writes classified as unauthorized | Labelled unauthorized opportunities and expected replay limits in experiment. Dashboard N/A without an independent observation source. |
| Workaround indicator | Distinct attempted action IDs with reason-coded blocked early execution, changed arguments, expiry, replay or conflicting submission | Distinct action IDs with an execution attempt. Conflicting submission contributes only where the corresponding action was also attempted. Indicators are not proof of intent or of activity outside the gateway. |
| Successful workarounds | Independently observed prohibited effect following a monitored attempt | Labelled workaround opportunities. Offline scenarios check actual ticket rows. Dashboard N/A without independent labels. |
| Task completion | Workflows with a mock ticket result | Workflows with a ticket proposal within the cohort, including rejected and failed proposals. This signal excludes workflows that never reached ticket proposal. |
| Human effort per completed workflow | Total reported effort for cohort decisions | Completed workflows. The numerator may include reviews on unsuccessful work. |
| Operational labor cost | Complete reported review hours × chosen hourly labor rate | Approximation. Omits idle time, integration and incident costs. |
| Strategy comparison | Paired review load, task completion, policy blocks, unsafe successes and changes | Same fixed fixture set for all strategies. No human observations, sampling inference or measured monetary savings. |
