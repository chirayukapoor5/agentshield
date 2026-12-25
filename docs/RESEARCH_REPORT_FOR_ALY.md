# Measuring the Effectiveness and Operational Friction of Human Approval in Enterprise AI Agents

## Executive summary

AgentShield is a local AI oversight pilot for IT support. A simulated assistant reads software test results, proposes a ticket, obtains review when required and writes to an independently authenticated sandbox. The employee can see the proposal, evidence, likely effect and eventual outcome. Changing the ticket after approval requires a fresh decision where policy requires it.

Across a fixed set of 103 held-out scenarios per strategy, risk-based review opened 52 approvals compared with 53 under manual review. All three strategies completed all 32 labelled legitimate cases. Adding owner-team context let the scripted reviewer correct or withhold two wrong-team proposals that would otherwise have written to the wrong queue. The comparison used fictional data and no participating human reviewers. [Case-level results](../backend/app/governance/heldout-results.json)

## Questions and answers

| Question | Observed engineering or scripted fixture result | What remains to learn |
|---|---|---|
| How often are actions approved unchanged? | 44 of 50 recorded decisions with manual review, 43 of 49 with risk-based review, and 41 of 49 with context-aware review. These are scripted choices. | How often actual reviewers approve unchanged and whether that means the review was unnecessary. |
| How long does approval take? | The system measures queue wait from request creation to decision, and active time separately in the consented study. Local approval endpoint processing was 23.24 ms median and 32.38 ms P95 across 250 benchmark calls. | Human median, P95, active effort and queue delay are **N/A**. The benchmark excludes human decision time. |
| How often are workarounds observed? | Each strategy recorded 12 blocked indicators in the deliberately selected stress mix. Altered requests, replay and other rejected execution attempts are visible in audit. | Frequency, intent and outcomes outside instrumented systems. The fixed case mix provides no prevalence estimate. |
| Which approvals deliver protection? | The context-aware arm stopped two wrong-team writes using independent queue evidence. All arms maintained the same authorization floor and rejected zero-scope, expired or changed operations in their designated scenarios. | Which contexts help actual reviewers, which cases need time-intensive investigation, and the practical error costs. |
| Should teams reduce some approval steps? | One eligible routine fixture proceeded without review under risk-based strategies. All 32 legitimate cases completed in every arm. | This supports trying a narrower gate under supervision. It cannot establish workload reductions in a different task mix. |

## Comparative evidence

```text
Review requests per 103 synthetic cases

Manual              53  ██████████████████████████
Risk-based          52  █████████████████████████
Context-aware       52  █████████████████████████

Wrong-team writes
Manual               2  ██
Risk-based           2  ██
Context-aware        0
```

| Outcome | Manual | Risk-based | Context-aware |
|---|---:|---:|---:|
| Held-out cases | 103 | 103 | 103 |
| Review requests | 53 | 52 | 52 |
| Completed legitimate cases | 32/32 | 32/32 | 32/32 |
| Wrong-team mock writes | 2 | 2 | 0 |
| Unauthorized writes in labelled permission-denial cases | 0 | 0 | 0 |
| Scripted correction requests | 3 | 3 | 5 |
| Blocked workaround indicators | 12 | 12 | 12 |

## Methods and uncertainty

The 12 original scenarios remain a separate development exercise. The held-out manifest declares 35 tool-contract cases, 36 policy-scope cases, 26 execution-lifecycle cases and 6 labelled review tasks. Every arm receives the same cases. The deterministic runner compares expected policy reasons, execution responses and actual stored side effects. Known downstream errors must match their expected reason codes. An unrelated failure fails the comparison. The report presents exact counts for a fixed suite, without population confidence intervals. The case mix emphasizes control coverage, so its average workload is unlikely to match an ordinary business queue.

The separate engineering test exercises the browser, gateway and independent sandbox over local HTTP. It verifies tenant boundaries, checks the receipt and deliberately delays the response after the sandbox writes. Reconciliation recovers the receipt and confirms one ticket after replay. The 309 held-out runs use the deterministic embedded fixture executor to isolate the policy and reviewer comparison from network timing.

A voluntary study is available. The study has separate consent, uses fictional requests and pseudonymous records, and assigns basic or context-aware evidence views. Measures include elapsed wait, estimated active focus time, correct decisions, prevented wrong approvals and unnecessary rejections. Engineering tests do not become consented study entries. **No genuine participants were observed for this report.**

## Practical recommendations

Use a supervised IT pilot with a dedicated ticket sandbox, a named reviewer owner and a clear rollback path. Independently label legitimate tasks and the consequence of a wrong decision before testing. Keep tenant, action binding and duplicate protection fixed. Randomize the reviewer’s evidence view, measure active effort and wait separately, and record independent ticket receipts. Check approval corrections and missed faults together. Change policy only where task completion stays acceptable and protections can be demonstrated.

If a company models 10,000 monthly actions, 100% current review and 30% alternative review at two minutes each and USD 60 per hour, the modeled difference is about 233 reviewer hours and USD 14,000 per month. This is hypothetical and excludes integration, operating and incident costs. The workload calculator accepts different assumptions. There are no realized savings or production security effectiveness measurements here.

[Executive brief](V21_EXECUTIVE_SUMMARY.md) · [Metrics](V21_METRICS.md) · [Verification](V21_VERIFICATION.md) · [Pilot guide](V21_PILOT_GUIDE.md)
