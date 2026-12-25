from datetime import datetime, timedelta
from types import SimpleNamespace as Record

from app.governance.metrics import summarize


DAY = datetime(2026, 8, 1)


def event(kind, action, day=0, workflow="ticket", **data):
    return Record(kind=kind, action_id=action, workflow_id=workflow, at=DAY + timedelta(days=day),
                  agent_id="agent-a", risk="review", policy_version=1, data=data)


def decision(action, value, day, **extras):
    return event("approval_decided", action, day, decision=value, reviewer_seconds=None,
                 wait_seconds=50, modified=True, **extras)


def test_late_decisions_follow_original_proposal_cohort_and_classify_lineage():
    rows = [
        event("agent_request", "original", tool="create_incident"),
        event("approval_created", "original"),
        decision("original", "request_changes", 1),
        event("agent_request", "revised", 1, tool="create_incident"),
        event("action_modified", "revised", 1, parent_id="original"),
        event("approval_created", "revised", 1),
        decision("revised", "approve", 1),
        event("execution_attempt", "revised", 1),
        event("execution_failed", "revised", 1),
        event("agent_request", "retried", 2, tool="create_incident"),
        event("action_retried", "retried", 2, parent_id="revised"),
        event("approval_created", "retried", 2),
        decision("retried", "approve", 3),
        event("execution_attempt", "retried", 3),
        event("execution_succeeded", "retried", 3, ticket_id="ticket"),
        event("duplicate_request", "retried", 3),
    ]
    actions = {"original": Record(fingerprint="one"), "revised": Record(fingerprint="two"),
               "retried": Record(fingerprint="two")}
    original = summarize(rows, None, actions=actions, start=DAY, end=DAY + timedelta(days=1))
    retry = summarize(rows, None, actions=actions, start=DAY + timedelta(days=2))
    overall = summarize(rows, None, actions=actions)
    assert original["requests"] == original["original_proposals"] == original["changes_requested"] == 1
    assert original["pending_in_cohort"] == 0
    assert original["modification_rate"] == {"value": 1.0, "numerator": 1, "denominator": 1}
    assert original["ticket_completion_rate"]["value"] == 1.0
    assert retry["identical_retries"] == retry["approved_after_changes"] == retry["duplicate_requests"] == 1
    assert retry["modified_resubmissions"] == retry["workflow_count"] == 0
    assert overall["requests"] == 3 and overall["workflow_count"] == 1
    assert overall["execution_failures"] == overall["execution_successes"] == 1


def test_identical_retry_of_original_is_unchanged_and_window_is_half_open():
    rows = [
        event("agent_request", "first", -1, tool="create_incident"),
        event("approval_created", "first", -1),
        decision("first", "approve", -1),
        event("execution_failed", "first", -1),
        event("agent_request", "retry", tool="create_incident"),
        event("action_retried", "retry", parent_id="first"),
        event("approval_created", "retry"),
        decision("retry", "approve", 1),
        event("agent_request", "later", 1, tool="create_incident"),
    ]
    result = summarize(rows, 60, start=DAY, end=DAY + timedelta(days=1))
    assert result["identical_retries"] == result["approved_unchanged"] == 1
    assert result["unchanged_approval_rate"]["value"] == 1
    assert result["original_proposals"] == result["modified_resubmissions"] == 0
    assert result["requests"] == 1 and result["workflow_count"] == 0
    assert result["estimated_labor_cost"] is None
    assert summarize(rows, 60, start=DAY, as_of=DAY)["pending_in_cohort"] == 1


def test_rejection_cancellation_expiry_and_duplicate_are_separate():
    rows = []
    for action in ("rejected", "expired", "unused", "canceled", "open"):
        rows.extend([event("agent_request", action, tool="create_incident"), event("approval_created", action)])
    rows.extend([
        decision("rejected", "reject", 1),
        event("approval_expired", "expired", 1, prior="pending"),
        decision("unused", "approve", 1),
        event("approval_expired", "unused", 2, prior="approved"),
        event("action_cancelled", "canceled", 1),
        event("duplicate_request", "open", 1),
    ])
    result = summarize(rows, None, start=DAY, end=DAY + timedelta(days=1))
    assert result["requests"] == result["original_proposals"] == 5
    assert result["rejected"] == result["expired_pending"] == result["expired_after_approval"] == 1
    assert result["duplicate_requests"] == result["pending_in_cohort"] == 1
    assert result["execution_successes"] == result["execution_failures"] == 0
    assert result["timeout_rate"]["value"] == 0.2
    assert result["workflow_review_rate"]["value"] == 1
    assert result["workflow_approval_rate"]["value"] == 1
