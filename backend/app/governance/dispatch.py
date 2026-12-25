"""Recoverable delivery between the gateway and the independent sandbox."""

from app.core.config import settings

from .downstream import OutcomeUnknown, SandboxClient
from .gateway import emit, get_action, latest_policy, lock_tenant, start_write, utcnow
from .models import MockTicket
from .policy import evaluate

PENDING = "dispatch_pending"


def can_dispatch(action):
    return bool(settings.GOVERNANCE_SANDBOX_URL and action.tool == "create_incident")


def deliver(db, agent, action, *, reconcile=False, retry=False):
    """Run on a locked tenant after the dispatch intent is committed."""
    actor = f"agent:{agent.id}"
    try:
        client = SandboxClient()
        receipt = client.exchange(action, lookup=True) if reconcile else None
        if receipt is None:
            if reconcile and not retry:
                return None, "receipt_pending"
            now = utcnow()
            policy = latest_policy(db, action.tenant_id)
            fresh = evaluate(agent, policy, action.tool, action.arguments, now)
            if (not agent.active or agent.expires_at <= now or now >= action.expires_at or policy is None
                    or policy.version != action.policy_version or fresh.effect != action.decision
                    or fresh.effect == "DENY"):
                emit(db, "dispatch_retry_blocked", now, actor, action=action, reason="authorization_no_longer_valid")
                return None, "receipt_pending"
            if reconcile:
                emit(db, "dispatch_retried", now, actor, action=action)
            receipt = client.exchange(action)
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
