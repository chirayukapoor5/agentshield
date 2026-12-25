# AgentShield V2 delivery

| Original prototype | V2 local pilot |
|---|---|
| In-process permission wrapper | Central FastAPI gateway with tenant, scoped agent and policy enforcement |
| Boolean approval callback | Durable authenticated review with expiry, change requests, resubmission and escalation |
| Basic decision logging | Persisted request, approval, execution and failure evidence |
| Standalone tools and scanner preview | LangGraph-to-MCP IT triage, isolated mock ticket execution and governance dashboard |
| Synthetic security tests | Paired review-strategy evaluation, dual-database security tests and local benchmark |

The [README](../README.md#enterprise-governance-pilot) walks through the no-paid-API demonstration. [Architecture](ENTERPRISE_ARCHITECTURE.md) · [Security and verification](V2_VERIFICATION_REPORT.md) · [Experiment results](EXPERIMENT_RESULTS.md) · [Business case](BUSINESS_CASE.md) · [Pilot plan](ENTERPRISE_PILOT_PLAN.md)

## Five evidence-backed CV bullets

- Extended AgentShield into a local multi-tenant FastAPI governance pilot using scoped agent credentials, default-deny policies, versioned decisions and Next.js monitoring.
- Built authenticated approvals with exact-argument binding, expiry, version rechecks and atomic mock ticket execution. Verified approval replay and concurrent execution prevention in SQLite and PostgreSQL.
- Integrated offline LangGraph, OpenAI-compatible tool calls and MCP CI evidence with an isolated ticket system. Verified the complete reviewer-to-execution path in Chromium.
- Reproduced 36 scripted scenario-strategy runs. Risk-based review reduced requests from 12 to 11 per fixed arm, with all four legitimate tasks completed and five designated control cases blocked.
- Measured a 32.3 ms median and 46.9 ms P95 proposal latency across 80 local SQLite ASGI requests. Added persisted-event analytics for approval behavior, review wait and outcome correlations.

## LinkedIn project description

I built AgentShield V2 to help teams decide where human approval adds protection in agent workflows. The local pilot routes CI triage through a default-deny gateway, binds each approval to the proposed action and records whether the action actually ran. I verified the approval and mock-ticket workflow with FastAPI, PostgreSQL, SQLite, Next.js, LangGraph and MCP.

In 36 deterministic offline scenario-strategy runs, risk-based review opened 11 requests versus 12 for manual review across the same twelve cases. All strategies completed four legitimate tasks and blocked five designated unauthorized attempts. Context-aware scripted review caught one wrong-queue recommendation. The next step is a consented, controlled study of reviewer effort and decision quality.

## Shareable research summary for Aly Metwaly

I used your questions about unchanged approvals, review delay, workarounds and protective interventions to design a local CI-triage experiment. Three strategies ran against the same twelve fixed cases. Risk-based rules reduced review requests from 12 to 11; all strategies completed the four legitimate tasks and blocked the five designated control attempts. The context-aware arm prevented one incorrect mock ticket because a scripted reviewer could see the independently supplied owner queue. These results demonstrate the measurement and control paths in a lab. A controlled human study can test whether the same context improves decisions or reduces active review time. [Research report](RESEARCH_REPORT_FOR_ALY.md)
