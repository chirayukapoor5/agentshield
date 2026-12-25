# Review an AI assistant’s request

AgentShield gives an employee a chance to check important work before an assistant acts. Start with the [local guided simulation](http://127.0.0.1:3000/governance/demo) to practice without using a live account. The simulation includes a reset button and covers a correction, routine work, expiry and a repeated action.

## In the live pilot

1. Sign in with the reviewer account from the pilot setup. The **Employee** view opens at **Approval inbox**.
2. Open the request to **Create a support ticket**. The card explains the issue, affected team, priority, evidence and why you need to review it.
3. If the wrong team is listed, choose **Request changes** and **Wrong team**, then select **Record decision**. The ticket stays on hold.
4. Ask the demo assistant to send a revised proposal. It appears as a fresh request with the corrected team. Review it and choose **Approve** when the details are right.
5. The assistant runs the approved action. In **Overview**, check **Recent mock incidents**. The review’s completed status and the ticket record are separate evidence of the outcome.
6. Use **Include completed or expired** to see earlier decisions. **Technical details** shows the request ID, exact inputs, reviewer and policy version if you need to investigate.

If you choose **Reject**, the assistant cannot use that approval to create a ticket. If you request a correction, changed details go through a fresh decision. Some actions may require a new request if their deadline passes. A pending ticket confirmation means the pilot is checking the downstream receipt.

The **Manager** view shows workload, waiting time, observed workaround indicators and completion. The **Developer** view shows assistants, their allowed tools, policies and event traces. Changing views changes the navigation. Your existing account permissions still apply.

## Where it can help

| Example | What AgentShield would do | Status |
|---|---|---|
| IT support | Let an assistant read software checks, explain a failed run and ask before creating a sensitive ticket. | Implemented with fictional CI data and an isolated ticket system. |
| Customer service | Let an assistant prepare a refund or account update and route sensitive changes to the right employee. | Future integration. The pilot has no payment or customer account access. |
| Internal documents | Let an assistant read approved material and ask before sharing a sensitive document with a new audience. | Future integration. The pilot has no document or external sharing access. |

The pilot protects supported actions that go through its gateway. It cannot catch every mistake or observe activity in systems it does not control.
