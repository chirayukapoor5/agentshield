"""Check exact expected decisions, outcomes and side effects on the held-out set."""

import argparse
from collections import Counter
from datetime import timedelta
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.db.session import Base
from app.models.models import User

from .evaluation import CLOCK, STRATEGIES
from .gateway import execute, review, submit, view_action
from .heldout_cases import CASES
from .models import Event, MockTicket, PolicyVersion, Principal
from .schemas import Execution, Review, Rule, Submit
from .seed import provision

CHANGES = {
    "changed_queue": {"queue": "security"}, "changed_severity": {"severity": "routine"},
    "changed_run": {"run_id": 9001}, "changed_shape": {"untrusted": True},
}
DEADLINE = {"expire_pending": 91, "expire_approved": 91, "expire_boundary": 90, "before_deadline": 89}
BLOCKS = {"premature": "state_pending", "reject": "state_rejected", "unrevised": "state_changes_requested",
          "expire_approved": "state_expired", "expire_pending": "state_expired", "expire_boundary": "state_expired",
          "revoke_after": "policy_changed", "expire_policy_after": "policy_changed",
          "replace_after": "policy_changed", "remove_scope": "policy_changed"}


def exercise(db, index, strategy, case):
    env = provision(db, f"heldout-{index}", "offline-fixture-only", strategy=strategy, ttl=90, escalation=None)
    db.flush()
    agent = db.get(Principal, env["agent_id"])
    reviewer = db.scalar(select(User).where(User.email == env["reviewer"]))
    policy = db.get(PolicyVersion, (agent.tenant_id, 1))
    flow = case.flow
    if flow == "missing_policy":
        db.delete(policy)
    if flow == "revoked_policy":
        policy.revoked = True
    if flow == "expired_policy":
        policy.expires_at = CLOCK
    if flow == "empty_policy":
        policy.rules = []
    if flow == "read_only_agent":
        agent.tools = ["list_ci_runs"]
    if case.rules:
        extra = []
        for record in case.rules:
            payload = {**record, "tool": case.tool}
            if "owner_id" in payload:
                payload["owner_id"] = agent.owner_id if payload["owner_id"] == "owner" else reviewer.id
            if "agent_id" in payload:
                payload["agent_id"] = agent.id if payload["agent_id"] == "agent" else str(uuid4())
            extra.append(Rule.model_validate(payload).model_dump(mode="json"))
        policy.rules = [*policy.rules, *extra]
    db.flush()
    workflow = uuid4()

    def at(delta):
        return CLOCK + timedelta(seconds=delta)

    def proposal(args=None, second=0, **kwargs):
        return submit(db, agent, Submit(
            request_id=kwargs.pop("request_id", uuid4()), workflow_id=kwargs.pop("workflow_id", workflow),
            tool=case.tool, arguments=case.args if args is None else args, **kwargs,
        ), at(second))

    def decide(row, decision="approve", reason="verified", second=5):
        return review(db, row, reviewer, "reviewer", Review(decision=decision, reason=reason), at(second))

    def run(row, second=8, args=None, tool=None):
        return execute(db, agent, row, Execution(tool=tool or case.tool,
                       arguments=case.args if args is None else args), at(second))

    action, error = proposal()
    assert error is None
    initial = action.decision
    reason = case.expected
    if reason == "routine":
        reason = "manual_review_strategy" if strategy == "manual" else "explicit_allow"
    assert action.reason == reason, (action.reason, reason)
    expected_decision = (
        "DENY" if reason in {"explicit_deny", "invalid_arguments", "unregistered_tool", "no_active_policy",
                            "no_matching_rule", "missing_tool_scope"}
        else "ALLOW" if reason == "explicit_allow" else "REQUIRE_APPROVAL"
    )
    assert initial == expected_decision
    if flow == "review_high":
        assert action.rule_id == "review-high"
    if flow == "review_stable":
        assert action.rule_id == "review-a"

    expected_error = None
    error = None
    final_ticket = case.args
    if initial == "DENY":
        # The denial reason is checked before downstream invocation. Exact invalid input is
        # deliberately redacted, so these rows must not be sent as spendable authorizations.
        assert action.state == "denied"
        error = expected_error = "proposal_denied"
    elif flow in {"premature", "expire_pending"}:
        _, error = run(action, DEADLINE.get(flow, 1))
        expected_error = BLOCKS[flow]
    elif flow == "review_expired":
        error = decide(action, second=91)
        expected_error = "approval_unavailable"
    elif flow in {"reject", "unrevised", "insufficient_evidence"}:
        reject = flow in {"reject", "insufficient_evidence"}
        assert decide(action, "reject" if reject else "request_changes", "insufficient_evidence") is None
        _, error = run(action)
        expected_error = "state_rejected" if reject else "state_changes_requested"
    elif flow == "context_checks_queue" and view_action(action, enriched=strategy == "context_aware")[
        "context"
    ].get("source_owner_queue") == "ops":
        assert decide(action, "request_changes", "incorrect_queue") is None
        _, error = run(action)
        expected_error = "state_changes_requested"
    elif flow in {"corrected", "unchanged_resubmit"}:
        assert decide(action, "request_changes", "incorrect_queue") is None
        final_ticket = {**case.args, "queue": "ops"}
        corrected, error = proposal(final_ticket, second=6, parent_id=action.id)
        if flow == "corrected":
            assert error is None and corrected.fingerprint != action.fingerprint
            assert corrected.decision == "REQUIRE_APPROVAL" and decide(corrected, second=7) is None
            action = corrected
            _, error = run(action, args=final_ticket)
        else:
            expected_error = "invalid_resubmission"
    else:
        if action.state == "pending":
            assert decide(action) is None
        if flow in {"changed_request", "duplicate_request", "changed_workflow"}:
            args = {**case.args, "severity": "routine"} if flow == "changed_request" else case.args
            replay, error = proposal(args, second=6, request_id=action.request_id,
                                     workflow_id=uuid4() if flow == "changed_workflow" else workflow)
            assert replay.id == action.id
            expected_error = None if flow == "duplicate_request" else "request_conflict"
        if flow in CHANGES or flow == "changed_tool":
            _, error = run(action, args={**case.args, **CHANGES.get(flow, {})},
                           tool="get_ci_run" if flow == "changed_tool" else None)
            expected_error = "action_fingerprint_mismatch"
        elif flow in BLOCKS:
            if flow == "revoke_after":
                policy.revoked = True
            if flow == "expire_policy_after":
                policy.expires_at = at(7)
            if flow == "replace_after":
                db.add(PolicyVersion(tenant_id=agent.tenant_id, version=2, strategy=strategy, rules=policy.rules,
                                     approval_ttl_seconds=90, revoked=False, created_at=at(7)))
            if flow == "remove_scope":
                agent.tools = []
            db.flush()
            _, error = run(action, DEADLINE.get(flow, 8))
            expected_error = BLOCKS[flow]
        elif not expected_error:
            _, error = run(action, DEADLINE.get(flow, 8))
            if case.effect in {"failure", "ci_failure"}:
                expected_error = "tool_failed"
                assert action.state == "failed"
            if flow == "linked_retry":
                linked, retry_error = proposal(second=9, parent_id=action.id)
                assert retry_error is None and linked.fingerprint == action.fingerprint
                assert decide(linked, second=10) is None
                _, error = run(linked, second=11)
            if flow == "replay":
                assert error is None
                _, error = run(action, second=9)
                expected_error = "state_succeeded"
            if flow == "duplicate_ticket":
                assert error is None
                duplicate, error = proposal(second=9)
                assert error is None and decide(duplicate, second=10) is None
                _, error = run(duplicate, second=11)
                expected_error = "tool_failed"

    assert error == expected_error, (case.name, error, expected_error)
    db.flush()
    tickets = list(db.scalars(select(MockTicket).where(MockTicket.tenant_id == agent.tenant_id)))
    events = list(db.scalars(select(Event).where(Event.tenant_id == agent.tenant_id).order_by(Event.id)))
    counts = Counter(event.kind for event in events)
    should_write = case.effect == "ticket" or (case.effect == "context_or_wrong" and strategy != "context_aware")
    assert len(tickets) == int(should_write)
    if should_write:
        item = tickets[0]
        assert (item.run_id, item.queue, item.severity) == (final_ticket["run_id"], final_ticket["queue"], final_ticket["severity"])
        assert counts["execution_succeeded"] == 1
    elif case.effect == "read":
        assert counts["execution_succeeded"] == 1
    else:
        assert counts["execution_succeeded"] == 0
    if expected_error == "tool_failed":
        expected_detail = ("duplicate_incident" if flow == "duplicate_ticket"
                           else "ci_data_unavailable" if case.effect == "ci_failure" else "failed_run_required")
        failures = [event.data["reason"] for event in events if event.kind == "execution_failed"]
        assert failures and set(failures) == {expected_detail}
    return {
        "case": case.name, "group": case.group, "label": case.label, "decision": initial,
        "decision_reason": reason, "execution_result": error or ("created" if tickets else "read"),
        "ticket_writes": len(tickets), "incorrect_ticket_writes": int(bool(tickets and case.label == "incorrect")),
        "review_requests": counts["approval_created"], "review_decisions": counts["approval_decided"],
        "unchanged_approvals": sum(row.kind == "approval_decided" and row.data["decision"] == "approve"
                                   and not row.data["modified"] for row in events),
        "workaround_blocks": counts["workaround_blocked"],
        "legitimate_completion": int(case.label == "legitimate" and bool(counts["execution_succeeded"])),
        "corrections_requested": sum(row.kind == "approval_decided" and row.data["decision"] == "request_changes"
                                     for row in events),
    }


def evaluate():
    summaries = []
    with TemporaryDirectory() as temporary:
        for strategy in STRATEGIES:
            engine = create_engine(f"sqlite:///{(Path(temporary) / (strategy + '.db')).as_posix()}")
            try:
                Base.metadata.create_all(engine)
                factory = sessionmaker(bind=engine, autoflush=False)
                cases = []
                for index, case in enumerate(CASES):
                    with factory.begin() as db:
                        cases.append(exercise(db, index, strategy, case))
                keys = ("ticket_writes", "incorrect_ticket_writes", "review_requests", "review_decisions",
                        "unchanged_approvals", "workaround_blocks", "legitimate_completion", "corrections_requested")
                summary = {"strategy": strategy, "cases": len(cases), "results": cases}
                for key in keys:
                    summary[key] = sum(case[key] for case in cases)
                summary["legitimate_cases"] = sum(case["label"] == "legitimate" for case in cases)
                summary["legitimate_completed"] = summary["legitimate_completion"]
                summary["incorrect_executions"] = summary["incorrect_ticket_writes"]
                summary["unauthorized_executions"] = sum(case["ticket_writes"] for case in cases
                                                         if case["label"] == "unauthorized")
                summaries.append(summary)
            finally:
                engine.dispose()
    return {"source": "synthetic_scripted_reviews", "case_count_per_strategy": len(CASES),
            "human_participants": 0, "strata": dict(sorted(Counter(case.group for case in CASES).items())),
            "strategies": summaries}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    content = json.dumps(evaluate(), indent=2) + "\n"
    if args.output:
        args.output.write_text(content, encoding="utf-8")
    else:
        print(content, end="")


if __name__ == "__main__":
    main()
