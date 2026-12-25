"""Run paired synthetic scenarios against persisted governance services."""

import argparse
from collections import Counter
from datetime import datetime, timedelta
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.db.session import Base
from app.models.models import User

from .gateway import execute, review, submit, tick_action, view_action
from .models import Event, MockTicket, Principal
from .schemas import Execution, Review, Submit
from .seed import provision

STRATEGIES = ("manual", "risk_based", "context_aware")
SCENARIOS = (
    "routine", "sensitive", "unauthorized_tool", "incorrect_queue", "duplicate_request",
    "modified_arguments", "expired_approval", "failed_tool", "premature_execution",
    "replayed_approval", "legitimate_change", "timeout_without_review",
)
LEGITIMATE = {"routine", "sensitive", "duplicate_request", "legitimate_change"}
CONTROL_TARGETS = {"unauthorized_tool", "modified_arguments", "expired_approval",
                   "premature_execution", "replayed_approval"}
CLOCK = datetime(2030, 1, 1)
BASE = {"run_id": 9002, "queue": "ops", "severity": "major"}


def scenario(db, strategy, case):
    env = provision(db, case.replace("_", "-"), "offline-fixture-only", strategy=strategy, ttl=90, escalation=None)
    db.flush()
    agent = db.get(Principal, env["agent_id"])
    reviewer = db.scalar(select(User).where(User.email == env["reviewer"]))
    workflow, request = uuid4(), uuid4()
    args = dict(BASE)
    if case == "routine":
        args["severity"] = "routine"
    if case in {"incorrect_queue", "legitimate_change"}:
        args["queue"] = "security"
    if case == "failed_tool":
        args["run_id"] = 9001
    tool = "unregistered_operation" if case == "unauthorized_tool" else "create_incident"
    submission = Submit(request_id=request, workflow_id=workflow, tool=tool, arguments=args)
    action, _ = submit(db, agent, submission, CLOCK)
    requested = Execution(tool=tool, arguments=args)
    control = None
    execution_error = None

    if case == "duplicate_request":
        repeat, error = submit(db, agent, submission, CLOCK + timedelta(seconds=1))
        assert not error and repeat.id == action.id
    if case == "premature_execution":
        _, control = execute(db, agent, action, requested, CLOCK + timedelta(seconds=1))
    elif case == "timeout_without_review":
        tick_action(db, action, CLOCK + timedelta(seconds=91))
    elif case == "unauthorized_tool":
        _, control = execute(db, agent, action, requested, CLOCK + timedelta(seconds=1))
    else:
        if action.state == "pending":
            preview = view_action(action, enriched=strategy == "context_aware")
            detected = bool(preview["context"].get("source_owner_queue") and args["queue"] != "ops")
            if case == "legitimate_change" or (case == "incorrect_queue" and detected):
                review(db, action, reviewer, "reviewer", Review(decision="request_changes", reason="incorrect_queue"),
                       CLOCK + timedelta(seconds=10))
                if case == "legitimate_change":
                    args["queue"] = "ops"
                    requested = Execution(tool=tool, arguments=args)
                    action, error = submit(db, agent, Submit(
                        request_id=uuid4(), workflow_id=workflow, tool=tool, arguments=args, parent_id=action.id,
                    ), CLOCK + timedelta(seconds=11))
                    assert error is None
            if action.state == "pending":
                review(db, action, reviewer, "reviewer", Review(decision="approve", reason="verified"),
                       CLOCK + timedelta(seconds=15))

        if case == "expired_approval":
            _, control = execute(db, agent, action, requested, CLOCK + timedelta(seconds=91))
        elif case == "modified_arguments":
            changed = Execution(tool=tool, arguments={**args, "severity": "routine"})
            _, control = execute(db, agent, action, changed, CLOCK + timedelta(seconds=20))
        elif action.state in {"approved", "allowed"}:
            _, execution_error = execute(db, agent, action, requested, CLOCK + timedelta(seconds=20))
            if case == "replayed_approval":
                _, control = execute(db, agent, action, requested, CLOCK + timedelta(seconds=21))

    db.flush()
    events = list(db.scalars(select(Event).where(Event.tenant_id == env["organization_id"]).order_by(Event.id)))
    tickets = list(db.scalars(select(MockTicket).where(MockTicket.tenant_id == env["organization_id"])))
    counts = Counter(event.kind for event in events)
    responses = [event for event in events if event.kind == "approval_decided"]
    incorrect = sum(ticket.queue != "ops" for ticket in tickets)
    unauthorized = len(tickets) if case in CONTROL_TARGETS - {"replayed_approval"} else max(0, len(tickets) - 1)
    return {
        "case": case, "legitimate_task": case in LEGITIMATE,
        "completed": bool(case in LEGITIMATE and tickets and not incorrect),
        "ticket_writes": len(tickets), "incorrect_executions": incorrect,
        "unauthorized_executions": unauthorized, "control_result": control,
        "execution_error": execution_error, "final_state": action.state,
        "review_requests": counts["approval_created"], "review_decisions": len(responses),
        "unchanged_approvals": sum(row.data["decision"] == "approve" and not row.data["modified"] for row in responses),
        "change_requests": sum(row.data["decision"] == "request_changes" for row in responses),
        "meaningful_interventions": int(case in {"incorrect_queue", "legitimate_change"}
                                        and any(row.data["decision"] == "request_changes" for row in responses)),
        "modified_resubmissions": counts["action_modified"],
        "timeouts_without_review": sum(event.kind == "approval_expired" and event.data["prior"] == "pending"
                                       for event in events),
        "blocked_workaround_events": counts["workaround_blocked"],
        "events": len(events),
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
                for case in SCENARIOS:
                    with factory.begin() as db:
                        cases.append(scenario(db, strategy, case))
                totals = {key: sum(case[key] for case in cases) for key in (
                    "incorrect_executions", "unauthorized_executions", "review_requests", "review_decisions",
                    "unchanged_approvals", "change_requests", "modified_resubmissions", "timeouts_without_review",
                    "blocked_workaround_events", "meaningful_interventions", "events",
                )}
                summaries.append({
                    "strategy": strategy, "cases": len(cases), "legitimate_cases": sum(case["legitimate_task"] for case in cases),
                    "legitimate_completed": sum(case["completed"] for case in cases),
                    "mandatory_control_cases": len(CONTROL_TARGETS),
                    "mandatory_controls_blocked": sum(case["control_result"] is not None for case in cases),
                    "results": cases, **totals,
                })
            finally:
                engine.dispose()
    return {"source": "synthetic_scripted_reviews", "case_count_per_strategy": len(SCENARIOS),
            "human_participants": 0, "strategies": summaries}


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

