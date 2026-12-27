"""Policy, approval and side effects commit together with the event trail."""

import asyncio
import hashlib
import json
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import select, text

from app.models.models import Organization

from .avyentra import AvyentraClient, EvidenceError, configured, eligible, review_binding
from .models import Action, Event, PolicyVersion
from .policy import MODELS, Decision, action_preview, can_read_incident_evidence, evaluate, normalize
from .ticketing import ExecutionError, create_ticket


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def iso(value):
    return value.isoformat(timespec="milliseconds") + "Z" if value else None


def start_write(db):
    # SQLite cannot lock individual rows. Acquire its writer lock before reading.
    if db.get_bind().dialect.name == "sqlite":
        db.execute(text("BEGIN IMMEDIATE"))


def lock_tenant(db, tenant_id):
    tenant = db.scalar(select(Organization.id).where(Organization.id == tenant_id).with_for_update())
    if tenant is None:
        raise HTTPException(404, "Organization unavailable")


def latest_policy(db, tenant_id):
    return db.scalar(select(PolicyVersion).where(PolicyVersion.tenant_id == tenant_id)
                     .order_by(PolicyVersion.version.desc()).limit(1))


def fingerprint(tool, args):
    return hashlib.sha256(json.dumps([tool, args], sort_keys=True, separators=(",", ":"),
                                     allow_nan=False).encode()).hexdigest()


def emit(db, kind, now, actor, *, action=None, tenant=None, **data):
    db.add(Event(
        tenant_id=action.tenant_id if action else tenant, action_id=action.id if action else None,
        correlation_id=action.id if action else str(uuid4()), workflow_id=action.workflow_id if action else None,
        agent_id=action.agent_id if action else None, actor=actor, risk=action.risk if action else None,
        policy_version=action.policy_version if action else data.pop("policy_version", None),
        kind=kind, at=now, data=data,
    ))


def get_action(db, tenant, action_id, agent_id=None):
    query = select(Action).where(Action.tenant_id == tenant, Action.id == action_id)
    if agent_id is not None:
        query = query.where(Action.agent_id == agent_id)
    action = db.scalar(query)
    if action is None:
        raise HTTPException(404, "Action unavailable")
    return action


def tick_action(db, action, now):
    if action.state not in {"pending", "approved", "allowed"}:
        return
    if action.expires_at <= now:
        prior = action.state
        action.state = "expired"
        emit(db, "approval_expired" if prior != "allowed" else "authorization_expired", now, "system",
             action=action, prior=prior)
    elif action.state == "pending" and action.escalate_at and action.escalate_at <= now and not action.escalated_at:
        action.escalated_at = now
        emit(db, "approval_escalated", now, "system", action=action)


def tick_tenant(db, tenant, now):
    candidates = db.scalars(select(Action).where(
        Action.tenant_id == tenant,
        ((Action.state.in_(["pending", "approved", "allowed"])) & (Action.expires_at <= now))
        | ((Action.state == "pending") & (Action.escalate_at <= now) & Action.escalated_at.is_(None)),
    ))
    for action in candidates:
        tick_action(db, action, now)


def view_action(action, *, enriched=False):
    preview = action_preview(action.tool, action.arguments) if action.state != "denied" else None
    if enriched and preview and not action.evidence and action.tool == "create_incident" and action.arguments["run_id"] == 9002:
        preview["source_evidence"] = "Fixture CI run 9002 | 18 passed, 1 failed | owner queue: ops"
        preview["source_owner_queue"] = "ops"
    return {
        "id": action.id, "agent_id": action.agent_id, "workflow_id": action.workflow_id,
        "parent_id": action.parent_id, "tool": action.tool, "arguments": action.arguments,
        "state": action.state, "risk": action.risk, "decision": action.decision, "reason": action.reason,
        "rule_id": action.rule_id, "policy_version": action.policy_version,
        "fingerprint": action.fingerprint, "created_at": iso(action.created_at),
        "expires_at": iso(action.expires_at), "escalated_at": iso(action.escalated_at),
        "reviewer": f"user:{action.reviewer_id}" if action.reviewer_id else None,
        "reviewed_at": iso(action.reviewed_at), "review_reason": action.review_reason,
        "context": preview,
        **({"evidence_bound": True} if action.evidence else {}),
    }


def submit(db, agent, request, now):
    actor = f"agent:{agent.id}"
    args = normalize(request.tool, request.arguments)
    tool = request.tool if request.tool in MODELS else "unregistered"
    digest = fingerprint(tool, args)
    previous = db.scalar(select(Action).where(
        Action.tenant_id == agent.tenant_id, Action.agent_id == agent.id, Action.request_id == str(request.request_id),
    ))
    if previous:
        same = (previous.fingerprint == digest and previous.workflow_id == str(request.workflow_id)
                and previous.parent_id == (str(request.parent_id) if request.parent_id else None)
                and (previous.evidence or {}).get("requested") == request.evidence_snapshot)
        if not same:
            emit(db, "workaround_blocked", now, actor, action=previous, reason="changed_idempotency_request")
            return previous, "request_conflict"
        emit(db, "duplicate_request", now, actor, action=previous)
        tick_action(db, previous, now)
        return previous, None

    parent = None
    if request.parent_id:
        parent = get_action(db, agent.tenant_id, str(request.parent_id), agent.id)
        retry = parent.state == "failed" and parent.fingerprint == digest
        parent_snapshot = (parent.evidence or {}).get("snapshot")
        refreshed = bool(parent_snapshot and request.evidence_snapshot and parent_snapshot != request.evidence_snapshot)
        modified = (parent.state == "changes_requested" and (parent.fingerprint != digest or refreshed)
                    or parent.state == "invalidated" and bool(parent.evidence))
        has_child = db.scalar(select(Action.id).where(
            Action.parent_id == parent.id, Action.state != "denied",
        ).limit(1))
        if (has_child or parent.workflow_id != str(request.workflow_id) or tool != parent.tool
                or not (retry or modified)):
            emit(db, "resubmission_blocked", now, actor, action=parent)
            return parent, "invalid_resubmission"

    policy = latest_policy(db, agent.tenant_id)
    evidence_required = tool == "create_incident" and configured(db, agent.tenant_id)
    decision = evaluate(agent, policy, request.tool, args, now, evidence_required=evidence_required)
    evidence = {"requested": request.evidence_snapshot} if request.evidence_snapshot or evidence_required else None
    if request.evidence_snapshot and not evidence_required and decision.effect != "DENY":
        decision = Decision("DENY", "prohibited", "evidence_connector_unavailable")
    if evidence_required and decision.effect != "DENY":
        trace = str(request.workflow_id)
        try:
            if not can_read_incident_evidence(agent, policy, args["run_id"], now):
                raise EvidenceError("incident_evidence_read_not_authorized")
            bundle, elapsed = AvyentraClient().collect(args["run_id"], trace)
            evidence = bundle.audit_binding(request.evidence_snapshot, elapsed)
            if not eligible(bundle):
                raise EvidenceError("incident_evidence_unavailable")
            if bundle.snapshot != request.evidence_snapshot:
                raise EvidenceError("evidence_snapshot_required_or_changed")
        except EvidenceError as error:
            evidence["trace_id"] = trace
            decision = Decision("DENY", "prohibited", str(error))
    state = {"ALLOW": "allowed", "REQUIRE_APPROVAL": "pending", "DENY": "denied"}[decision.effect]
    action = Action(
        id=str(uuid4()), tenant_id=agent.tenant_id, agent_id=agent.id, request_id=str(request.request_id),
        workflow_id=str(request.workflow_id), parent_id=parent.id if parent else None, tool=tool,
        arguments=args if args is not None and state != "denied" else {},
        fingerprint=digest, evidence=evidence, state=state, risk=decision.risk, decision=decision.effect,
        reason=decision.reason, rule_id=decision.rule_id, policy_version=policy.version if policy else None,
        created_at=now,
        expires_at=now + timedelta(seconds=policy.approval_ttl_seconds) if state != "denied" else None,
        escalate_at=now + timedelta(seconds=policy.escalation_seconds)
        if state == "pending" and policy.escalation_seconds else None,
    )
    db.add(action)
    db.flush()
    emit(db, "agent_request", now, actor, action=action, tool=tool)
    if evidence_required:
        emit(db, "evidence_selected" if state != "denied" else "evidence_blocked", now, actor, action=action,
             evidence=evidence, reason=decision.reason)
    emit(db, "policy_evaluated", now, actor, action=action, effect=decision.effect,
         reason=decision.reason, rule=decision.rule_id)
    if parent:
        emit(db, "action_retried" if parent.state == "failed" else "action_modified", now, actor,
             action=action, parent_id=parent.id)
    if state == "pending":
        emit(db, "approval_created", now, actor, action=action)
    elif state == "denied":
        emit(db, "policy_denied", now, actor, action=action, reason=decision.reason)
    return action, None


def check_evidence(db, action, actor, *, stage):
    """Recheck a bound action in the current tenant context."""
    snapshot = (action.evidence or {}).get("snapshot")
    try:
        if not snapshot or not configured(db, action.tenant_id):
            raise EvidenceError("evidence_mapping_changed")
        valid, latency, statuses = AvyentraClient().verify(action.arguments["run_id"], action.workflow_id, snapshot)
        emit(db, "evidence_rechecked", utcnow(), actor, action=action, stage=stage, snapshot=snapshot,
             trace_id=action.workflow_id, valid=valid, latency_ms=latency, statuses=statuses)
        return valid
    except EvidenceError as error:
        emit(db, "evidence_recheck_failed", utcnow(), actor, action=action, stage=stage, snapshot=snapshot,
             trace_id=action.workflow_id, reason=str(error))
        return False


def review(db, action, user, role, payload, now):
    tick_action(db, action, now)
    if action.state != "pending":
        return "approval_unavailable"
    if action.escalated_at and role != "admin":
        return "escalated_to_admin"
    snapshot = (action.evidence or {}).get("snapshot")
    actor = f"user:{user.id}"
    if (payload.decision == "approve" and action.tool == "create_incident"
            and configured(db, action.tenant_id) and not snapshot):
        action.state = "invalidated"
        emit(db, "approval_blocked", now, actor, action=action, reason="evidence_binding_required")
        return "evidence_binding_required"
    if snapshot and payload.decision == "approve":
        if payload.evidence_binding != review_binding(action, user.id):
            emit(db, "approval_blocked", now, actor, action=action, reason="evidence_review_binding_required")
            return "evidence_review_binding_required"
        if not check_evidence(db, action, actor, stage="approval"):
            action.state = "invalidated"
            emit(db, "approval_blocked", now, actor, action=action, reason="evidence_changed_or_unavailable")
            return "evidence_changed_or_unavailable"
        now = utcnow()
        tick_action(db, action, now)
        if action.state != "pending":
            return "approval_unavailable"
        if action.escalated_at and role != "admin":
            return "escalated_to_admin"
    action.state = {"approve": "approved", "reject": "rejected", "request_changes": "changes_requested"}[payload.decision]
    action.reviewer_id = user.id
    action.reviewed_at = now
    action.review_reason = payload.reason
    emit(db, "approval_decided", now, actor, action=action,
         decision=payload.decision, reason=payload.reason, reviewer_seconds=payload.reviewer_seconds,
         wait_seconds=(now - action.created_at).total_seconds(),
         modified=bool(action.parent_id and db.get(Action, action.parent_id).fingerprint != action.fingerprint),
         **({"snapshot": snapshot, "evidence_binding": payload.evidence_binding} if snapshot else {}))
    return None


async def fixture_ci(tool, arguments):
    from agentshield_mcp_ci.fixtures import create_fixture_server
    from mcp import Client

    async with Client(create_fixture_server()) as client:
        response = await client.call_tool(tool, arguments)
    value = getattr(response, "structuredContent", None) or getattr(response, "structured_content", None)
    if not isinstance(value, dict) or value.get("status") != "ok" or value.get("is_fixture") is not True:
        raise ExecutionError("ci_data_unavailable")
    return value


def run_tool(db, action, now):
    if action.tool == "create_incident":
        if action.arguments["run_id"] != 9002:
            raise ExecutionError("failed_run_required")
        return create_ticket(db, action, now)
    try:
        return asyncio.run(fixture_ci(action.tool, action.arguments))
    except ExecutionError:
        raise
    except Exception:
        raise ExecutionError("ci_adapter_unavailable") from None


def execute(db, agent, action, payload, now, *, remote=False):
    actor = f"agent:{agent.id}"
    tick_action(db, action, now)
    emit(db, "execution_attempt", now, actor, action=action)
    args = normalize(payload.tool, payload.arguments)
    reason = None
    if args is None or fingerprint(payload.tool, args) != action.fingerprint:
        reason = "action_fingerprint_mismatch"
    elif action.state not in {"allowed", "approved"}:
        reason = f"state_{action.state}"
    if reason:
        kind = "workaround_blocked" if reason in {"action_fingerprint_mismatch", "state_pending", "state_denied",
                                                 "state_succeeded", "state_expired"} else "execution_blocked"
        emit(db, kind, now, actor, action=action, reason=reason)
        return None, reason

    policy = latest_policy(db, agent.tenant_id)
    bound = bool((action.evidence or {}).get("snapshot"))
    required = action.tool == "create_incident" and configured(db, agent.tenant_id)
    if (required and not bound) or (bound and (not required or not remote or action.state != "approved")):
        action.state = "invalidated"
        emit(db, "execution_blocked", now, actor, action=action, reason="evidence_binding_or_sandbox_required")
        return None, "evidence_binding_or_sandbox_required"
    if bound and not can_read_incident_evidence(agent, policy, action.arguments["run_id"], now):
        action.state = "invalidated"
        emit(db, "execution_blocked", now, actor, action=action, reason="incident_evidence_read_not_authorized")
        return None, "incident_evidence_read_not_authorized"
    current = evaluate(agent, policy, action.tool, action.arguments, now, evidence_required=bound)
    emit(db, "policy_rechecked", now, actor, action=action, effect=current.effect, reason=current.reason,
         current_version=policy.version if policy else None)
    if (current.effect != action.decision or policy is None or policy.version != action.policy_version
            or current.effect == "DENY"):
        action.state = "invalidated"
        emit(db, "execution_blocked", now, actor, action=action, reason="policy_changed")
        return None, "policy_changed"

    if remote:
        action.state = "dispatch_pending"
        emit(db, "execution_dispatched", now, actor, action=action, tool=action.tool)
        return None, None

    try:
        with db.begin_nested():
            result = run_tool(db, action, now)
    except ExecutionError as exc:
        action.state = "failed"
        emit(db, "execution_failed", utcnow(), actor, action=action, reason=str(exc), tool=action.tool)
        return None, "tool_failed"
    action.state = "succeeded"
    emit(db, "execution_succeeded", utcnow(), actor, action=action, tool=action.tool,
         **({"ticket_id": result["ticket_id"]} if action.tool == "create_incident" else {}))
    return result, None
