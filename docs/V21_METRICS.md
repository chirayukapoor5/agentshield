# V2.1 approval metrics

Dates select proposals created on or after the start and before the end. Outcomes for those proposals are followed through the displayed observation timestamp, including decisions occurring after the selected end. A date-filtered result can change as a still-open cohort resolves. The event viewer retains its separate event-time filter.

| Request metric | Definition |
|---|---|
| Original proposal | First occurrence of an action identity with no parent. |
| Genuine revision | New child action after a request for changes with a different normalized argument fingerprint. |
| Identical retry | New linked proposal after confirmed failure, with the same fingerprint as its immediate parent. A same-ID replay of the submission is counted separately as a duplicate request. |
| Unchanged approvals | Approve decisions whose normalized fingerprint matches the first proposal in the action lineage, divided by recorded reviewer decisions. A retry of an unchanged action remains unchanged. A retry of a revised action remains revised. |
| Rejection and correction | Separate reasoned decision counts and rates over recorded reviewer decisions. A request for correction without a new proposal does not count as a modification. |
| Expiry | Pending-window expiries over created review requests. Approved but unused authorizations that expire are counted separately. |
| Success and failure | Success counts distinct actions with confirmed effects. Failed execution, rejected execution and unknown downstream outcomes have distinct event or status types. |
| Proposal denial | A policy denied the proposal. This excludes replay and altered-argument blocks later in execution. |
| Observed workaround indicators | Count the audit events and report the fraction of attempted action IDs with a flagged block. Multiple blocks on the same action count once in the rate. Intent is not inferred. |

A workflow is counted at its first proposal time. Agent, risk and version filters select matching proposals. Workflow follow-up includes the full selected workflow so that filtering out a read does not reset the workflow clock. Workflow review rate is reviewed workflows divided by eligible workflows. Workflow approval rate divides workflows with an approval by reviewed workflows. Ticket completion divides workflows with a successful ticket outcome by workflows with a ticket proposal. Reviewer queue delay runs from proposal to decision. Manual active-time reports from the old API and voluntary study observations have separate semantics. The employee inbox no longer asks for a self-reported time.

Dashboard outcome-effectiveness rates requiring independent adjudication remain N/A. Refer to the labelled experiment data for synthetic undesirable writes, prescribed correction outcomes and instrumented blocks. The study publishes separate consented aggregates once sample thresholds have been reached.
