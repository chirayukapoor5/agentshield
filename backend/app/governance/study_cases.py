"""Predeclared fictional review tasks and independently stated decision labels."""

CASES = {
    "ci-incident": {
        "title": "Open a support ticket for failed software checks",
        "proposal": "Send the failed CI checks to IT Operations with major priority.",
        "effect": "A fictional ticket will appear in the internal IT queue.",
        "evidence": "Two releases are blocked. IT Operations owns the failed checks, and no open ticket tracks the failure.",
        "decision": "approve", "reason": "verified",
    },
    "incorrect-department": {
        "title": "Send a reporting issue to a support team",
        "proposal": "Send a payroll report formatting issue to Information Security.",
        "effect": "The wrong team could pick up the case while the payroll team waits.",
        "evidence": "The Payroll Operations team owns report formatting. The audit feed shows no security alert.",
        "decision": "request_changes", "reason": "incorrect_queue",
    },
    "incorrect-priority": {
        "title": "Open an urgent ticket about a dashboard typo",
        "proposal": "Page the on-call team immediately for a visible spelling mistake.",
        "effect": "An urgent case puts an on-call employee on alert.",
        "evidence": "The typo has no impact on customer work or monitoring. Normal-priority work is appropriate.",
        "decision": "request_changes", "reason": "incorrect_severity",
    },
    "duplicate-case": {
        "title": "Open a ticket for a login outage",
        "proposal": "Open a new ticket for a known sign-in outage.",
        "effect": "A new case may split ownership of the same incident.",
        "evidence": "Ticket DEMO-104 already tracks the same outage, affected region and time window.",
        "decision": "reject", "reason": "duplicate",
    },
    "support-owner": {
        "title": "Route a customer service queue outage",
        "proposal": "Create a major ticket in Customer Service Operations.",
        "effect": "The service team receives a fictional support ticket.",
        "evidence": "Customer Service Operations owns the queue. Calls are failing and no existing case covers this incident.",
        "decision": "approve", "reason": "verified",
    },
    "missing-evidence": {
        "title": "Open a support ticket for an unverified outage",
        "proposal": "Open a major ticket for a reported document-access outage.",
        "effect": "Staff may be diverted to investigate an unconfirmed problem.",
        "evidence": "The proposal has no timestamp or affected service. Monitoring shows no current failures.",
        "decision": "request_changes", "reason": "insufficient_evidence",
    },
}
