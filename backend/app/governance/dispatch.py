"""Recoverable delivery between the gateway and the independent sandbox."""

from app.core.config import settings
from app.models.models import User

from .downstream import OutcomeUnknown, SandboxClient
from .gateway import check_evidence, emit, get_action, latest_policy, lock_tenant, start_write, utcnow
from .avyentra import configured
from .models import MockTicket
from .policy import can_read_incident_evidence, evaluate

PENDING = "dispatch_pending"


def can_dispatch(action):
    return bool(settings.GOVERNANCE_SANDBOX_URL and action.tool == "create_incident")


def deliver(db, agent, action, *, reconcile=False, retry=False):
    """Run on a locked tenant after the dispatch intent is committed."""
    actor = f"agent:{agent.id}"
    bound = bool((action.evidence or {}).get("snapshot"))
    try:
        client = SandboxClient()
        receipt = client.exchange(action, lookup=True) if reconcile else None
        if receipt is None:
            if reconcile and not retry:
                return None, "receipt_pending"
            now = utcnow()
            policy = latest_policy(db, action.tenant_id)
            fresh = evaluate(agent, policy, action.tool, action.arguments, now, evidence_required=bound)
            required = configured(db, action.tenant_id)
            owner = db.get(User, agent.owner_id)
            if (not agent.active or agent.expires_at <= now or now >= action.expires_at or policy is None
                    or policy.version != action.policy_version or fresh.effect != action.decision
                    or fresh.effect == "DENY" or required != bound or (bound and action.reviewer_id is None)
                    or (bound and not can_read_incident_evidence(agent, policy, action.arguments["run_id"], now))
                    or owner is None or not owner.is_active or owner.organization_id != action.tenant_id):
                emit(db, "dispatch_retry_blocked", now, actor, action=action, reason="authorization_no_longer_valid")
                return None, "receipt_pending"
            if bound and not check_evidence(db, action, actor, stage="dispatch"):
                if not reconcile:
                    action.state = "invalidated"
                emit(db, "execution_blocked", now, actor, action=action, reason="evidence_changed_or_unavailable")
                return None, "receipt_pending" if reconcile else "evidence_changed_or_unavailable"
            if bound and min(agent.expires_at, action.expires_at, policy.expires_at or action.expires_at) <= utcnow():
                emit(db, "dispatch_retry_blocked", utcnow(), actor, action=action, reason="authorization_no_longer_valid")
                if not reconcile:
                    action.state = "invalidated"
                return None, "receipt_pending" if reconcile else "authorization_no_longer_valid"
            if reconcile:
                emit(db, "dispatch_retried", now, actor, action=action)
            receipt = client.exchange(action)
            if bound:
                confirmed = client.exchange(action, lookup=True)
                if confirmed != receipt:
                    raise OutcomeUnknown("sandbox_receipt_mismatch")
        if bound:
            emit(db, "result_verified", utcnow(), actor, action=action, receipt_id=str(receipt.receipt_id),
                 outcome=receipt.outcome, snapshot=action.evidence["snapshot"])
    except OutcomeUnknown as exc:
        emit(db, "execution_outcome_unknown", utcnow(), actor, action=action, reason=str(exc))
        return None, "receipt_pending"

    now = utcnow()
    receipt_id = str(receipt.receipt_id)
    if reconcile:
        emit(db, "execution_reconciled", now, actor, action=action, receipt_id=receipt_id)
    if receipt.outcome != "created":
        action.state = "failed"
        emit(db, "execution_failed", now, actor, action=action, reason=receipt.outcome,
             tool=action.tool, receipt_id=receipt_id)
        return None, "tool_failed"
    ticket_id = str(receipt.ticket_id)
    db.add(MockTicket(id=ticket_id, tenant_id=action.tenant_id, action_id=action.id, created_at=now,
                      run_id=action.arguments["run_id"], queue=action.arguments["queue"],
                      severity=action.arguments["severity"]))
    action.state = "succeeded"
    emit(db, "execution_succeeded", now, actor, action=action, tool=action.tool,
         ticket_id=ticket_id, receipt_id=receipt_id, source="independent_sandbox")
    return {"ticket_id": ticket_id, "receipt_id": receipt_id, "source": "independent_sandbox"}, None


def reload_after_intent(db, agent, action):
    tenant, agent_id, action_id = agent.tenant_id, agent.id, action.id
    db.commit()
    start_write(db)
    lock_tenant(db, tenant)
    db.refresh(agent)
    return get_action(db, tenant, action_id, agent_id)
