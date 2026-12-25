# Measuring the Effectiveness and Operational Friction of Human Approval in Enterprise AI Agents

## Executive summary

Requiring approval for every agent action adds queue time and reviewer work. Requiring too little review can allow incorrect or unauthorized changes. AgentShield V2 is a local enterprise IT operations pilot designed to measure that trade-off. In a controlled offline comparison of twelve fixed scenarios per strategy, risk-based review reduced requests from 12 to 11, while all three strategies completed four of four labelled legitimate tasks and blocked five of five designated control cases. Context-aware review caught a wrong-queue recommendation that the other scripted strategies accepted. No human reviewers participated in the experiment.

## Business problem and research questions

Approval is only defensible when the protection it delivers justifies the operational delay. How often do reviewers approve unchanged? Which gates stop or correct an undesirable action? Where do wait times accumulate? Which monitored patterns suggest an attempt to work around review? The original prototype could wrap local tools and ask an approval callback. It lacked a persisted relationship between the decision, the actual executed action and the result, making these questions difficult to answer.

## Pilot architecture

A central gateway checks a scoped agent credential, tenant, tool permission and versioned policy. The agent can read sanitized CI metadata through MCP and propose an incident. A reviewer can approve, reject or request a correction. The approval authorizes the exact proposed operation, expires, and is consumed at execution. The isolated mock ticket remains linked to the policy evaluation and review. A dashboard displays the approval and execution trail and operational metrics.

## Measurement

Unchanged approval uses unchanged approvals divided by reviewer decisions. Approval wait runs from request creation to recorded decision, including queue time. Active effort is collected separately when reported. Modification and timeout use created approval requests as the cohort. Meaningful intervention requires independent evidence that a decision stopped or corrected an undesirable operation. Workaround indicators reflect observed early, altered, expired or replayed use inside the instrumented gateway. Real-world workaround prevalence needs independent observation.

## Experiment and results

The same twelve labelled scenarios ran under manual review, risk-based review and risk-based review with context. Mandatory controls stayed consistent. The runner compared recorded requests, decisions and actual mock ticket writes. Reviews were scripted. The engineering verification separately exercised API authorization, cross-tenant access, concurrent execution and storage failure. [Experiment evidence](EXPERIMENT_RESULTS.md) · [Engineering verification](V2_VERIFICATION_REPORT.md)

| Measure | Manual | Risk-based | Context-aware |
|---|---:|---:|---:|
| Review requests | 12 | 11 | 11 |
| Unchanged approvals / review decisions | 8/10 | 7/9 | 6/9 |
| Legitimate tasks completed | 4/4 | 4/4 | 4/4 |
| Designated unauthorized attempts blocked | 5/5 | 5/5 | 5/5 |
| Incorrect but authorized mock writes | 1 | 1 | 0 |

In the designated wrong-queue case, strategy C supplied independent ownership context that the scripted reviewer used to request changes. The test validates that the evidence is available and can affect a decision rule. It does not show how often a human would notice, whether context improves decision time, or how the fixture mix represents an enterprise workload. With twelve fixed cases per arm, one differently selected case can materially change the comparison.

## Recommendations and proposed pilot

Start with read-only CI access and route only sandbox ticket proposals through the gateway. Publish explicit scope and keep independently validated approval context short. Compare risk-based and context-aware review on the same adjudicated cases. With informed consent, separately collect queue wait, active reviewer effort, changed decisions and observed downstream effects. Assess both legitimate-task completion and control failures before removing mandatory gates. Estimate labor using the organization's own volume, loaded rate and reviewed fraction. No deployed customer savings or human behavior have been measured.

A limited pilot needs real identity provisioning, sandbox-only downstream credentials, independent reconciliation, queue ownership and a rollback procedure. Expand beyond mock ticketing after those controls have been demonstrated.
