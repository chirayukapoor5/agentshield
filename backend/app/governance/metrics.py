"""Calculate cohort metrics from persisted audit evidence."""

from collections import Counter, defaultdict
from math import ceil
from statistics import median


def measure(numerator, denominator):
    return {"value": numerator / denominator if denominator else None,
            "numerator": numerator, "denominator": denominator}


def summarize(events, hourly_cost):
    by_kind = defaultdict(list)
    for event in events:
        by_kind[event.kind].append(event)

    approvals = by_kind["approval_created"]
    responses = by_kind["approval_decided"]
    opened = {event.action_id for event in approvals}
    responses = [event for event in responses if event.action_id in opened]
    decisions = Counter(event.data["decision"] for event in responses)
    approved_unchanged = sum(event.data["decision"] == "approve" and not event.data["modified"] for event in responses)
    timed_out = {event.action_id for event in by_kind["approval_expired"] if event.data["prior"] == "pending"} & opened
    modified = {event.data["parent_id"] for event in by_kind["action_modified"]} & opened
    response_times = sorted(event.data["wait_seconds"] for event in responses)
    effort = [event.data["reviewer_seconds"] for event in responses if event.data["reviewer_seconds"] is not None]
    requests = by_kind["agent_request"]
    attempts = by_kind["execution_attempt"]
    workarounds = by_kind["workaround_blocked"]
    unique_workarounds = {event.action_id for event in workarounds}
    ticket_executions = [event for event in by_kind["execution_succeeded"] if "ticket_id" in event.data]
    starts = {}
    for event in requests:
        starts.setdefault(event.workflow_id, event.at)
    ticket_workflows = {event.workflow_id for event in requests if event.data["tool"] == "create_incident"}
    ends = {}
    for event in ticket_executions:
        ends.setdefault(event.workflow_id, event.at)
    completed = ticket_workflows & ends.keys()
    durations = [(ends[key] - starts[key]).total_seconds() for key in completed]
    effort_coverage = len(effort) == len(responses) and bool(responses)
    total_effort = sum(effort) if effort_coverage else None
    by_agent_wait = defaultdict(list)
    for event in responses:
        by_agent_wait[event.agent_id].append(event.data["wait_seconds"])
    return {
        "source": "synthetic_fixture",
        "requests": len(requests),
        "approvals": len(approvals),
        "pending_in_cohort": len(opened - {event.action_id for event in responses} - timed_out
                                 - {event.action_id for event in by_kind["action_cancelled"]}),
        "execution_successes": len(by_kind["execution_succeeded"]),
        "execution_failures": len(by_kind["execution_failed"]),
        "unchanged_approval_rate": measure(approved_unchanged, len(responses)),
        "rejection_rate": measure(decisions["reject"], len(responses)),
        "modification_rate": measure(len(modified), len(opened)),
        "timeout_rate": measure(len(timed_out), len(opened)),
        "approval_frequency": {risk: measure(sum(event.risk == risk for event in approvals),
                                              sum(event.risk == risk for event in requests))
                               for risk in ("low", "review", "prohibited")},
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
        "blocked_requests": len(by_kind["policy_denied"]),
        "blocked_workaround_events": len(workarounds),
        "observed_workaround_rate": measure(len(unique_workarounds & {event.action_id for event in attempts}),
                                            len({event.action_id for event in attempts})),
        "meaningful_intervention_rate": measure(0, 0),
        "incorrectly_blocked_legitimate_rate": measure(0, 0),
        "unauthorized_execution_rate": measure(0, 0),
        "successful_workaround_rate": measure(0, 0),
        "ticket_completion_rate": measure(len(completed), len(ticket_workflows)),
        "reviewer_seconds_per_completed_workflow": total_effort / len(completed) if effort_coverage and completed else None,
        "estimated_labor_cost": total_effort / 3600 * hourly_cost if effort_coverage and hourly_cost is not None else None,
        "hourly_cost_assumption": hourly_cost,
    }

