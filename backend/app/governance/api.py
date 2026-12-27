"""HTTP boundary for the local governance pilot."""

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from sqlalchemy import func, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db
from app.models.models import User

from .admission import admit
from .auth import authenticate_agent, authenticate_user, credential
from .avyentra import AvyentraClient, Bundle, EvidenceError, configured, eligible, review_binding
from .gateway import (
    emit, execute, get_action, iso, latest_policy, review, submit, tick_action, tick_tenant, utcnow, view_action,
)
from .dispatch import PENDING, can_dispatch, deliver, reload_after_intent
from .metrics import summarize
from .models import Action, Event, Membership, MockTicket, PolicyVersion, Principal
from .policy import evaluate
from .schemas import AgentInput, Execution, IncidentEvidence, MembershipInput, PolicyInput, Review, Submit

MAX_BODY = 8192
MAX_EVENT_WINDOW = 25000


class GovernanceRoute(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()

        async def route(request: Request):
            try:
                peer = request.client.host if request.client else "unknown"
                group = "study_enrollment" if request.url.path.endswith("/study/consent") else "governance"
                if not admit(peer, group):
                    return JSONResponse({"detail": "Pilot request limit reached"}, status_code=429,
                                        headers={"Retry-After": "60"})
                if request.method not in {"POST", "PUT"}:
                    return await handler(request)
                body = bytearray()
                async for chunk in request.stream():
                    if len(body) + len(chunk) > MAX_BODY:
                        return JSONResponse({"detail": "Payload exceeds pilot limit"}, status_code=413)
                    body.extend(chunk)

                async def receive():
                    return {"type": "http.request", "body": bytes(body), "more_body": False}

                return await handler(Request(request.scope, receive))
            except RequestValidationError:
                return JSONResponse({"detail": "Invalid governance request"}, status_code=422)
            except SQLAlchemyError:
                return JSONResponse({"detail": "Governance storage unavailable"}, status_code=503)

        return route


router = APIRouter(prefix="/governance", tags=["governance"], route_class=GovernanceRoute)
DB = Annotated[Session, Depends(get_db)]


def bearer(authorization: Annotated[str | None, Header()] = None):
    scheme, _, value = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not value or len(value) > 2048:
        raise HTTPException(401, "Bearer credential required")
    return value


Token = Annotated[str, Depends(bearer)]
ADMIN = {"admin"}
REVIEWERS = {"admin", "reviewer"}


class ReviewEvidence(Bundle):
    binding: str


def commit_result(db, data, error=None):
    db.commit()
    if error:
        return JSONResponse({"detail": error}, status_code=409)
    return data


def show_agent(row):
    return {"id": row.id, "label": row.label, "tools": row.tools, "active": row.active,
            "owner": f"user:{row.owner_id}", "expires_at": iso(row.expires_at)}


def show_policy(row):
    return {"version": row.version, "strategy": row.strategy, "rules": row.rules,
            "approval_ttl_seconds": row.approval_ttl_seconds, "escalation_seconds": row.escalation_seconds,
            "expires_at": iso(row.expires_at), "revoked": row.revoked, "created_at": iso(row.created_at)}


@router.get("/me")
def me(db: DB, token: Token):
    user, role = authenticate_user(db, token)
    return {"organization_id": user.organization_id, "organization": user.organization.name,
            "actor": f"user:{user.id}", "role": role, "source": "synthetic_fixture"}


@router.get("/agents")
def agents(db: DB, token: Token):
    user, _ = authenticate_user(db, token)
    return [show_agent(row) for row in db.scalars(select(Principal).where(Principal.tenant_id == user.organization_id)
                                                 .order_by(Principal.label, Principal.id))]


@router.post("/agents", status_code=201)
def register_agent(payload: AgentInput, db: DB, token: Token):
    user, _ = authenticate_user(db, token, roles=ADMIN, write=True)
    now = utcnow()
    agent_id = str(uuid4())
    key, digest = credential(agent_id)
    row = Principal(id=agent_id, tenant_id=user.organization_id, owner_id=user.id,
                    label=payload.label, token_digest=digest, tools=sorted(set(payload.tools)),
                    active=True, expires_at=now + timedelta(hours=payload.lifetime_hours))
    db.add(row)
    emit(db, "agent_registered", now, f"user:{user.id}", tenant=user.organization_id, agent_id=row.id)
    return commit_result(db, {**show_agent(row), "credential": key})


@router.post("/agents/{agent_id}/revoke")
def revoke_agent(agent_id: UUID, db: DB, token: Token):
    user, _ = authenticate_user(db, token, roles=ADMIN, write=True)
    row = db.scalar(select(Principal).where(Principal.tenant_id == user.organization_id, Principal.id == str(agent_id)))
    if row is None:
        raise HTTPException(404, "Agent unavailable")
    if row.active:
        row.active = False
        emit(db, "agent_revoked", utcnow(), f"user:{user.id}", tenant=user.organization_id, agent_id=row.id)
    return commit_result(db, show_agent(row))


@router.put("/members/{user_id}")
def assign_member(user_id: int, payload: MembershipInput, db: DB, token: Token):
    user, _ = authenticate_user(db, token, roles=ADMIN, write=True)
    target = db.scalar(select(User).where(User.id == user_id, User.organization_id == user.organization_id))
    if target is None:
        raise HTTPException(404, "User unavailable")
    if user.id == user_id:
        raise HTTPException(409, "Administrators cannot update their own role")
    membership = db.get(Membership, user_id)
    if membership is None:
        membership = Membership(user_id=user_id, tenant_id=user.organization_id)
        db.add(membership)
    membership.role = payload.role
    emit(db, "member_role_assigned", utcnow(), f"user:{user.id}", tenant=user.organization_id,
         member=f"user:{user_id}", role=payload.role)
    return commit_result(db, {"actor": f"user:{user_id}", "role": payload.role})


@router.get("/policies")
def policies(db: DB, token: Token):
    user, _ = authenticate_user(db, token)
    rows = db.scalars(select(PolicyVersion).where(PolicyVersion.tenant_id == user.organization_id)
                     .order_by(PolicyVersion.version.desc()).limit(100))
    return [show_policy(row) for row in rows]


@router.post("/policies", status_code=201)
def publish_policy(payload: PolicyInput, db: DB, token: Token):
    user, _ = authenticate_user(db, token, roles=ADMIN, write=True)
    now = utcnow()
    previous = latest_policy(db, user.organization_id)
    for rule in payload.rules:
        if rule.agent_id and db.scalar(select(Principal.id).where(
            Principal.id == str(rule.agent_id), Principal.tenant_id == user.organization_id,
        )) is None:
            raise HTTPException(422, "Rule agent unavailable")
        if rule.owner_id and db.scalar(select(User.id).where(
            User.id == rule.owner_id, User.organization_id == user.organization_id,
        )) is None:
            raise HTTPException(422, "Rule owner unavailable")
    row = PolicyVersion(tenant_id=user.organization_id, version=previous.version + 1 if previous else 1,
                        strategy=payload.strategy, rules=[rule.model_dump(mode="json") for rule in payload.rules],
                        approval_ttl_seconds=payload.approval_ttl_seconds, escalation_seconds=payload.escalation_seconds,
                        expires_at=now + timedelta(hours=payload.lifetime_hours) if payload.lifetime_hours else None,
                        revoked=False, created_at=now)
    db.add(row)
    emit(db, "policy_published", now, f"user:{user.id}", tenant=user.organization_id, policy_version=row.version)
    return commit_result(db, show_policy(row))


@router.post("/policies/{version}/revoke")
def revoke_policy(version: int, db: DB, token: Token):
    user, _ = authenticate_user(db, token, roles=ADMIN, write=True)
    row = db.get(PolicyVersion, (user.organization_id, version))
    if row is None:
        raise HTTPException(404, "Policy unavailable")
    if not row.revoked:
        row.revoked = True
        emit(db, "policy_revoked", utcnow(), f"user:{user.id}", tenant=user.organization_id, policy_version=version)
    return commit_result(db, show_policy(row))


@router.post("/actions", status_code=201)
def propose(payload: Submit, db: DB, token: Token):
    agent = authenticate_agent(db, token, write=True)
    row, error = submit(db, agent, payload, utcnow())
    return commit_result(db, view_action(row), error)


@router.post("/incident-evidence", response_model=Bundle)
def incident_evidence(payload: IncidentEvidence, response: Response, db: DB, token: Token):
    agent = authenticate_agent(db, token, write=False)
    if not configured(db, agent.tenant_id):
        raise HTTPException(404, "Incident evidence unavailable")
    decision = evaluate(agent, latest_policy(db, agent.tenant_id), "get_test_summary",
                        {"run_id": payload.run_id}, utcnow())
    if decision.effect != "ALLOW":
        raise HTTPException(403, "Incident evidence read is not authorized")
    try:
        bundle, _ = AvyentraClient().collect(payload.run_id, payload.workflow_id)
    except EvidenceError as error:
        raise HTTPException(503, str(error)) from None
    response.headers["Cache-Control"] = "no-store"
    return bundle


@router.get("/actions/{action_id}")
def lookup_action(action_id: UUID, db: DB, token: Token):
    agent = authenticate_agent(db, token, write=False)
    return view_action(get_action(db, agent.tenant_id, str(action_id), agent.id))


@router.post("/actions/{action_id}/execute")
def run(action_id: UUID, payload: Execution, db: DB, token: Token):
    agent = authenticate_agent(db, token, write=True)
    row = get_action(db, agent.tenant_id, str(action_id), agent.id)
    remote = can_dispatch(row)
    result, error = execute(db, agent, row, payload, utcnow(), remote=remote)
    if remote and not error:
        row = reload_after_intent(db, agent, row)
        if row.state != PENDING:
            return commit_result(db, {}, f"state_{row.state}")
        result, error = deliver(db, agent, row)
    return execution_response(db, row, result, error)


@router.post("/actions/{action_id}/reconcile")
def reconcile_execution(action_id: UUID, db: DB, token: Token, retry: bool = False):
    agent = authenticate_agent(db, token, write=True)
    row = get_action(db, agent.tenant_id, str(action_id), agent.id)
    if row.state != PENDING or not can_dispatch(row):
        return commit_result(db, {}, f"state_{row.state}")
    result, error = deliver(db, agent, row, reconcile=True, retry=retry)
    return execution_response(db, row, result, error)


def execution_response(db, action, result, error):
    body = {"action": view_action(action), "result": result}
    if error == "receipt_pending":
        db.commit()
        return JSONResponse({**body, "detail": error}, status_code=202)
    return commit_result(db, body, error)


@router.post("/actions/{action_id}/cancel")
def cancel(action_id: UUID, db: DB, token: Token):
    agent = authenticate_agent(db, token, write=True)
    row = get_action(db, agent.tenant_id, str(action_id), agent.id)
    now = utcnow()
    tick_action(db, row, now)
    if row.state not in {"allowed", "pending", "approved", "changes_requested"}:
        return commit_result(db, {}, "action_unavailable")
    row.state = "cancelled"
    emit(db, "action_cancelled", now, f"agent:{agent.id}", action=row)
    return commit_result(db, view_action(row))


@router.post("/approvals/{action_id}/review")
def decide(action_id: UUID, payload: Review, db: DB, token: Token):
    user, role = authenticate_user(db, token, roles=REVIEWERS, write=True)
    row = get_action(db, user.organization_id, str(action_id))
    agent = db.get(Principal, row.agent_id)
    if agent.owner_id == user.id:
        raise HTTPException(403, "The agent owner cannot review this action")
    error = review(db, row, user, role, payload, utcnow())
    return commit_result(db, view_action(row), error)


@router.get("/approvals/{action_id}/evidence", response_model=ReviewEvidence)
def approval_evidence(action_id: UUID, response: Response, db: DB, token: Token):
    user, _ = authenticate_user(db, token, roles=REVIEWERS)
    row = get_action(db, user.organization_id, str(action_id))
    snapshot = (row.evidence or {}).get("snapshot")
    if not snapshot or row.state not in {"pending", "approved", "succeeded"} or not configured(db, row.tenant_id):
        raise HTTPException(404, "Review evidence unavailable")
    try:
        bundle, _ = AvyentraClient().collect(row.arguments["run_id"], row.workflow_id)
    except EvidenceError as error:
        raise HTTPException(503, str(error)) from None
    if bundle.snapshot != snapshot or not eligible(bundle):
        raise HTTPException(409, "Evidence changed. Ask the assistant to submit a fresh proposal.")
    response.headers["Cache-Control"] = "no-store"
    return ReviewEvidence(**bundle.model_dump(), binding=review_binding(row.fingerprint, snapshot))


@router.post("/approvals/reconcile")
def reconcile(db: DB, token: Token):
    user, _ = authenticate_user(db, token, roles=REVIEWERS, write=True)
    tick_tenant(db, user.organization_id, utcnow())
    return commit_result(db, {"status": "ok"})


def date_utc(value):
    if value is None:
        return None
    if value.tzinfo is None:
        raise HTTPException(422, "Date filters require a timezone")
    return value.astimezone(timezone.utc).replace(tzinfo=None)


def filters(
    organization: int | None = None, agent: UUID | None = None, workflow: UUID | None = None,
    risk: Literal["low", "review", "prohibited"] | None = None,
    version: Annotated[int | None, Query(ge=1)] = None, start: datetime | None = None, end: datetime | None = None,
):
    start, end = date_utc(start), date_utc(end)
    if start and end and start >= end:
        raise HTTPException(422, "Start must precede end")
    return organization, {"agent_id": str(agent) if agent else None, "workflow_id": str(workflow) if workflow else None,
                          "risk": risk, "policy_version": version}, start, end


Filter = Annotated[tuple, Depends(filters)]


def scoped(model, user, selection):
    organization, fields, start, end = selection
    if organization is not None and organization != user.organization_id:
        raise HTTPException(404, "Organization unavailable")
    date = model.at if model is Event else model.created_at
    query = select(model).where(model.tenant_id == user.organization_id)
    for key, value in fields.items():
        if value is not None:
            query = query.where(getattr(model, key) == value)
    if start is not None:
        query = query.where(date >= start)
    if end is not None:
        query = query.where(date < end)
    return query


@router.get("/approvals")
def inbox(db: DB, token: Token, selection: Filter, state: Literal["pending", "all"] = "pending"):
    user, _ = authenticate_user(db, token)
    query = scoped(Action, user, selection)
    if state == "pending":
        query = query.where(Action.state == "pending", Action.expires_at > utcnow())
    else:
        query = query.where(Action.decision == "REQUIRE_APPROVAL")
    rows = db.scalars(query.order_by(Action.escalated_at.is_(None), Action.created_at.desc(), Action.id).limit(100))
    versions = {row.version: row.strategy for row in db.scalars(
        select(PolicyVersion).where(PolicyVersion.tenant_id == user.organization_id)
    )}
    return [view_action(row, enriched=versions.get(row.policy_version) == "context_aware") for row in rows]


@router.get("/events")
def audit(db: DB, token: Token, selection: Filter, before_id: int | None = None):
    user, role = authenticate_user(db, token)
    query = scoped(Event, user, selection)
    if before_id is not None:
        query = query.where(Event.id < before_id)
    rows = db.scalars(query.order_by(Event.id.desc()).limit(100))
    return [{"id": event.id, "kind": event.kind, "at": iso(event.at), "actor": event.actor,
             "action_id": event.action_id, "correlation_id": event.correlation_id, "agent_id": event.agent_id,
             "workflow_id": event.workflow_id, "risk": event.risk, "version": event.policy_version,
             "organization": event.tenant_id, "data": audit_detail(event.data, role)} for event in rows]


def audit_detail(data, role):
    if role == "admin" or "evidence" not in data:
        return data
    return {**data, "evidence": {key: value for key, value in data["evidence"].items() if key != "references"}}


@router.get("/analytics")
def analytics(db: DB, token: Token, selection: Filter,
              hourly_cost: Annotated[float | None, Query(ge=0, le=10000, allow_inf_nan=False)] = None):
    user, _ = authenticate_user(db, token)
    _, fields, start, end = selection
    as_of = utcnow()
    cohort_workflows = scoped(Action, user, selection).with_only_columns(Action.workflow_id)
    rows = list(db.scalars(select(Event).where(
        Event.tenant_id == user.organization_id, Event.workflow_id.in_(cohort_workflows), Event.at <= as_of,
    ).order_by(Event.at, Event.id).limit(MAX_EVENT_WINDOW + 1)))
    if len(rows) > MAX_EVENT_WINDOW:
        raise HTTPException(422, "Narrow the proposal date range to calculate complete metrics")
    actions = {action.id: action for action in db.scalars(select(Action).where(
        Action.tenant_id == user.organization_id, Action.workflow_id.in_(cohort_workflows),
    ))}
    return {**summarize(rows, hourly_cost, actions=actions, fields=fields, start=start, end=end, as_of=as_of),
            "cohort_start": iso(start), "cohort_end": iso(end), "observed_through": iso(as_of)}


@router.get("/tickets")
def tickets(db: DB, token: Token):
    user, _ = authenticate_user(db, token)
    rows = list(db.scalars(select(MockTicket).where(MockTicket.tenant_id == user.organization_id)
                          .order_by(MockTicket.created_at.desc()).limit(100)))
    receipts = {event.action_id: event.data["receipt_id"] for event in db.scalars(
        select(Event).where(Event.tenant_id == user.organization_id, Event.kind == "execution_succeeded",
                            Event.action_id.in_([ticket.action_id for ticket in rows]))
    ) if "receipt_id" in event.data}
    return [{"id": ticket.id, "action_id": ticket.action_id, "run_id": ticket.run_id,
             "queue": ticket.queue, "severity": ticket.severity, "created_at": iso(ticket.created_at),
             **({"receipt_id": receipts[ticket.action_id]} if ticket.action_id in receipts else {})}
            for ticket in rows]


@router.get("/health")
def health(db: DB, token: Token):
    user, _ = authenticate_user(db, token)
    db.execute(text("SELECT 1"))
    policy = latest_policy(db, user.organization_id)
    events = db.scalar(select(func.count()).select_from(Event).where(Event.tenant_id == user.organization_id))
    return {"storage": "reachable", "dialect": db.get_bind().dialect.name, "event_count": events,
            "active_policy": policy.version if policy and not policy.revoked
            and (not policy.expires_at or policy.expires_at > utcnow()) else None,
            "ticketing": "independent sandbox" if settings.GOVERNANCE_SANDBOX_URL else "embedded fixture",
            "ci": "offline MCP fixtures"}


@router.get("/experiments")
def experiments(db: DB, token: Token):
    authenticate_user(db, token)
    artifact = Path(__file__).with_name("heldout-results.json")
    if not artifact.is_file():
        artifact = artifact.with_name("experiment-results.json")
    return json.loads(artifact.read_text(encoding="utf-8")) if artifact.is_file() else {"source": "unavailable"}
