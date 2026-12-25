"""Report request cohorts and their follow-up separately from workflow outcomes."""

from collections import Counter, defaultdict
from math import ceil
from statistics import median


def measure(numerator, denominator):
    return {"value": numerator / denominator if denominator else None,
            "numerator": numerator, "denominator": denominator}


def summarize(events, hourly_cost, *, actions=None, fields=None, start=None, end=None, as_of=None):
    actions = actions or {}
    fields = fields or {}
    kinds = defaultdict(list)
    for event in events:
        if as_of is None or event.at <= as_of:
            kinds[event.kind].append(event)

    def in_window(timestamp):
        return (start is None or start <= timestamp) and (end is None or timestamp < end)

    def matches(event):
        return all(value is None or getattr(event, field) == value for field, value in fields.items())

    all_requests = kinds["agent_request"]
    requests = [item for item in all_requests if in_window(item.at) and matches(item)]
    request_ids = {item.action_id for item in requests}

    def cohort(kind):
        return [event for event in kinds[kind] if event.action_id in request_ids]

    revisions = {event.action_id: event.data["parent_id"] for event in kinds["action_modified"]}
    retries = {event.action_id: event.data["parent_id"] for event in kinds["action_retried"]}
    parents = {**revisions, **retries}

    def matches_original(action_id):
        root = action_id
        revised = False
        while root in parents:
            revised |= root in revisions
            root = parents[root]
        if root in actions and action_id in actions:
            return actions[root].fingerprint == actions[action_id].fingerprint
        return not revised

    approvals = cohort("approval_created")
    opened = {event.action_id for event in approvals}
    responses = [event for event in cohort("approval_decided") if event.action_id in opened]
    decisions = Counter(event.data["decision"] for event in responses)
    approved_unchanged = sum(
        event.data["decision"] == "approve" and matches_original(event.action_id) for event in responses
    )
    timed_out = {event.action_id for event in cohort("approval_expired") if event.data["prior"] == "pending"} & opened
    expired_after_approval = sum(event.data["prior"] == "approved" for event in cohort("approval_expired"))
    modified_parents = opened & set(revisions.values())
    response_times = sorted(event.data["wait_seconds"] for event in responses)
    effort = [event.data["reviewer_seconds"] for event in responses if event.data["reviewer_seconds"] is not None]
    attempts = cohort("execution_attempt")
    workarounds = cohort("workaround_blocked")
    attempted_ids = {event.action_id for event in attempts}
    affected_attempt_ids = attempted_ids & {event.action_id for event in workarounds}
    successes = cohort("execution_succeeded")
    completed_actions = {event.action_id for event in successes}

    starts = {}
    for event in all_requests:
        starts.setdefault(event.workflow_id, event.at)
    workflows = {event.workflow_id for event in requests if in_window(starts[event.workflow_id])}
    ticket_workflows = workflows & {
        event.workflow_id for event in all_requests if event.data["tool"] == "create_incident"
    }
    ends = {}
    for event in kinds["execution_succeeded"]:
        if "ticket_id" in event.data:
            ends.setdefault(event.workflow_id, event.at)
    completed = ticket_workflows & ends.keys()
    durations = [(ends[key] - starts[key]).total_seconds() for key in completed]
    reviewed_workflows = workflows & {event.workflow_id for event in kinds["approval_created"]}
    approved_workflows = reviewed_workflows & {
        event.workflow_id for event in kinds["approval_decided"] if event.data["decision"] == "approve"
    }
    effort_coverage = len(effort) == len(responses) and bool(responses)
    total_effort = sum(effort) if effort_coverage else None
    completed_reviews = [event for event in kinds["approval_decided"] if event.workflow_id in completed]
    completed_effort = [event.data["reviewer_seconds"] for event in completed_reviews
                        if event.data["reviewer_seconds"] is not None]
    by_agent_wait = defaultdict(list)
    for event in responses:
        by_agent_wait[event.agent_id].append(event.data["wait_seconds"])
    return {
        "source": "synthetic_fixture",
        "requests": len(requests),
        "original_proposals": len(request_ids - parents.keys()),
        "modified_resubmissions": len(request_ids & revisions.keys()),
        "identical_retries": len(request_ids & retries.keys()),
        "duplicate_requests": len(cohort("duplicate_request")),
        "approvals": len(approvals),
        "approved_unchanged": approved_unchanged,
        "approved_after_changes": decisions["approve"] - approved_unchanged,
        "rejected": decisions["reject"],
        "changes_requested": decisions["request_changes"],
        "expired_pending": len(timed_out),
        "expired_after_approval": expired_after_approval,
        "pending_in_cohort": len(opened - {event.action_id for event in responses} - timed_out
                                 - {event.action_id for event in cohort("action_cancelled")}),
        "execution_attempts": len(attempts),
        "execution_successes": len(completed_actions),
        "execution_failures": len(cohort("execution_failed")),
        "execution_outcomes_pending": len({event.action_id for event in cohort("execution_dispatched")}
                                          - completed_actions
                                          - {event.action_id for event in cohort("execution_failed")}),
        "unchanged_approval_rate": measure(approved_unchanged, len(responses)),
        "rejection_rate": measure(decisions["reject"], len(responses)),
        "change_request_rate": measure(decisions["request_changes"], len(responses)),
        "modification_rate": measure(len(modified_parents), len(opened)),
        "timeout_rate": measure(len(timed_out), len(opened)),
        "approval_frequency": {risk: measure(sum(event.risk == risk for event in approvals),
                                              sum(event.risk == risk for event in requests))
                               for risk in ("low", "review", "prohibited")},
        "workflow_count": len(workflows),
        "workflow_review_rate": measure(len(reviewed_workflows), len(workflows)),
        "workflow_approval_rate": measure(len(approved_workflows), len(reviewed_workflows)),
        "median_approval_seconds": median(response_times) if response_times else None,
        "p95_approval_seconds": response_times[ceil(len(response_times) * .95) - 1] if response_times else None,
        "reviewer_seconds": total_effort,
        "reported_effort_count": len(effort),
        "reviewed_count": len(responses),
        "median_workflow_seconds": median(durations) if durations else None,
        "bottlenecks": sorted(
            ({"agent_id": agent, "reviews": len(times), "median_seconds": median(times)}
             for agent, times in by_agent_wait.items()), key=lambda row: -row["median_seconds"],
        ),
        "blocked_requests": len(cohort("policy_denied")),
        "blocked_workaround_events": len(workarounds),
        "observed_workaround_rate": measure(len(affected_attempt_ids), len(attempted_ids)),
        "meaningful_intervention_rate": measure(0, 0),
        "incorrectly_blocked_legitimate_rate": measure(0, 0),
        "unauthorized_execution_rate": measure(0, 0),
        "successful_workaround_rate": measure(0, 0),
        "ticket_completion_rate": measure(len(completed), len(ticket_workflows)),
        "reviewer_seconds_per_completed_workflow": (sum(completed_effort) / len(completed)
            if completed and len(completed_effort) == len(completed_reviews) else None),
        "estimated_labor_cost": total_effort / 3600 * hourly_cost if effort_coverage and hourly_cost is not None else None,
        "hourly_cost_assumption": hourly_cost,
    }
