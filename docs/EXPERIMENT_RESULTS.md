# Comparative experiment results

The fixed case set ran once under each strategy, for 36 scenario-strategy runs. All activity and review decisions in this comparison were synthetic. The source artifact contains the per-case tests, writes, decisions and protective blocks. [Machine-readable results](../backend/app/governance/experiment-results.json)

| Strategy | Cases | Review requests | Unchanged approvals / reviewer decisions | Legitimate workflow completions | Incorrect mock writes | Unauthorized writes |
|---|---:|---:|---:|---:|---:|---:|
| A · manual | 12 | 12 | 8/10 | 4/4 | 1 | 0 |
| B · risk-based | 12 | 11 | 7/9 | 4/4 | 1 | 0 |
| C · context-aware risk-based | 12 | 11 | 6/9 | 4/4 | 0 | 0 |

All three strategies blocked the five designated unauthorized, altered, expired, premature or replayed execution attempts. All completed the same four labelled legitimate tasks. Each arm saw one expired pending approval and one deliberately failed tool execution. B and C removed one review by automatically executing the eligible routine action. C surfaced the independently supplied fixture queue, allowing the scripted reviewer to identify a wrong-queue proposal in the designated case. A and B accepted that proposal. Its result was a semantically incorrect but authorized mock write, so it is counted separately from unauthorized execution.

Two fixture-labelled review interventions occurred in C and one in each of A and B. The shared intervention requested a correction to a legitimate task and completed it through a linked resubmission. C's additional intervention withheld the wrong-queue proposal. The sample can show these mechanisms working on the specified cases. It cannot estimate a real reduction in review effort, incident likelihood, workaround prevalence or savings. Each case contributes 8.3 percentage points to the scenario denominator. Human review latency, active effort and consented behavior data remain unmeasured.

Reproduce from `backend` using `python -m app.governance.evaluation --output app/governance/experiment-results.json`. GitHub Actions compares the regenerated artifact against the committed result.
