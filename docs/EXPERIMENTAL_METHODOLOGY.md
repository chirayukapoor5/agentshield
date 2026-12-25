# Experimental methodology

## Questions

How many reviews does mandatory review add on this task mix? Do risk-based rules preserve mandatory protection? Can independently sourced review context help a scripted reviewer detect a flawed recommendation? Which effects require human validation?

## Design

Run the same twelve labeled cases under `manual`, `risk_based` and `context_aware`. Each arm has a fresh SQLite database and each case a fresh organization. The runner invokes the same policy, approval and ticket services as the API and reads persisted events and ticket rows after each case. Gateway security and concurrency are separately tested over HTTP on SQLite and PostgreSQL. All arms use the same tool authorization rules, restricted-operation review floor and ticket uniqueness constraints. Labels cover legitimate routine and sensitive requests, out-of-scope tools, wrong queues, duplicates, changed arguments, expiry, tool failures, premature execution, replay, agreed revisions and unreviewed expiry.

The reviewer script normally approves presented eligible work. Across all arms, the scripted legitimate-change case requests a correction. For the erroneous queue case, the script requests a change when the reviewer payload exposes the independent source-owner queue. A and B have the basic action payload. C also has the fixture-derived source evidence. This comparison checks the effect of exposing that evidence to a fixed decision rule. It cannot measure human review quality. Event timestamps use scripted workflow deadlines, and wall time in this runner is excluded from human metrics.

From `backend` with the pilot dependencies installed:

```sh
python -m app.governance.evaluation --output app/governance/experiment-results.json
python -m app.governance.benchmark --requests 80 --concurrency 4
```

The twelve scenarios are fixed, purposive cases. A single case changes the scenario-level rate by 8.3 percentage points, and the set is not a probability sample. Keep each case outcome visible instead of reporting population confidence intervals. Separate real reviewer studies using an informed-consent protocol, randomized presentation order, independent task adjudication and opt-in active-time measurements.
