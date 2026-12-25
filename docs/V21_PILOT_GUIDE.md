# Supervised enterprise pilot

Start with fictional IT support tickets and one authorized CI workflow. Choose a reviewer group, an escalation owner and an operator responsible for policies, credentials and recovery. Have security approve exactly which assistant tools can be used. Keep write credentials with the gateway, limit access to the sandbox, and require a trace from proposal through downstream receipt.

## Adoption sequence

| Phase | Responsible team | Evidence to collect |
|---|---|---|
| Local lab | Developer and security reviewer | Correct a wrong-team ticket, confirm one downstream receipt, try a denied action and reconcile a lost response. |
| Voluntary study | Study facilitator | Use the consent page and fictional tasks. Report completion, accuracy, elapsed decision time and estimated active time by condition. |
| Supervised shadow run | Workflow owner and managers | Verify labels independently. Measure review volume and operations delays without allowing writes. Agree on a safe error threshold and rollback trigger. |
| Limited sandbox writing | Security and connector operators | Reconcile every receipt with an approved action. Investigate discrepancies, misroutes, duplicates, expired approvals and queue ownership. |
| Expand when evidence supports it | Sponsor and control owners | Confirm task completion, meaningful interventions, measured reviewer workload and production connector safeguards. |

The adoption barriers are operational. Reviewers need training, staffing and confidence that the request text reflects the action. Developers need time to register tools and remove direct write access. Owners need a policy change process and a way to monitor uncertain execution outcomes. Use the dashboard’s current-versus-alternative policy calculator to model costs with explicit assumptions. Compare the estimate with observed time and quality only when a supervised pilot has data.

## Running the local study

Set `PILOT_STUDY_ENABLED=true` before starting the Compose project. Open [the voluntary study](http://127.0.0.1:3000/governance/study). Give each participant the consent page and allow withdrawal. The app allocates six fixed fictional tasks in a randomized order to a basic or contextual condition. Capture no personal details and keep the study local. An admin can see aggregate results under **Manager → Experiments**. A condition requires three completed sessions before its decision and time metrics are displayed. Withdrawn sessions are excluded. The deployed pilot needs an agreed retention schedule and a facilitator-owned process for removing study datasets when the review ends.

Without consenting participants, human results are N/A. Tests and scripted fixtures use separate stores and are not participant observations.
