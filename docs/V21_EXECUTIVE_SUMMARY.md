# Measuring the Effectiveness and Operational Friction of Human Approval in Enterprise AI Agents

## Executive brief for Aly Metwaly

AgentShield is a checkpoint between an AI assistant and the systems it uses. It lets routine authorized work proceed, asks a person to review important actions, and records the downstream result. The implemented pilot handles fictional IT support tickets.

### Controlled findings

| Across 103 identical held-out cases per strategy | Manual | Risk-based | Context-aware risk-based |
|---|---:|---:|---:|
| Review requests | 53 | 52 | 52 |
| Unchanged approvals out of reviewer decisions | 44/50 | 43/49 | 41/49 |
| Labelled legitimate cases completed | 32/32 | 32/32 | 32/32 |
| Wrong-team writes | 2 | 2 | 0 |
| Unauthorized writes in labelled cases | 0 | 0 | 0 |
| Gateway workaround indicators blocked | 12 | 12 | 12 |

These are 309 deterministic scenario-strategy runs with scripted review decisions. The engineering browser test separately confirmed a correction, new approval, one independently stored ticket and its receipt. A deliberately delayed receipt did not cause a second ticket. Human waiting time, active review time and real-world workaround frequency are N/A.

## Pilot decision

The test supports removing the specific review gate on an eligible routine fixture. The effect on this intentionally adverse-heavy case mix was one fewer review. It does not estimate the savings on an enterprise workload. Exposing the owner team helped the scripted reviewer catch two wrong-team tickets. A supervised pilot should measure whether people see the same benefit.

Start with sandbox-only IT work. Keep mandatory restrictions and downstream credentials fixed. Independently label legitimate cases and undesirable proposals before comparing review strategies. Invite consenting participants, randomize presentation, record review time separately from system time, and validate both decision quality and ticket outcomes. Add a stop criterion for any unmatched downstream effect and name the manager responsible for escalation and rollback.

[Detailed report](RESEARCH_REPORT_FOR_ALY.md) · [Verification](V21_VERIFICATION.md) · [Per-case evidence](../backend/app/governance/heldout-results.json)
