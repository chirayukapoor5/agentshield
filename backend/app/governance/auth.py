"""Use database roles and an independently scoped agent bearer credential."""

import hashlib
import hmac
import re
import secrets

from fastapi import HTTPException
from sqlalchemy import select

from app.core.security import decode_access_token
from app.models.models import User

from .gateway import lock_tenant, start_write, utcnow
from .models import Membership, Principal

TOKEN = re.compile(r"asga\.([0-9a-f-]{36})\.([A-Za-z0-9_-]{43})")


def credential(agent_id):
    secret = secrets.token_urlsafe(32)
    return f"asga.{agent_id}.{secret}", hashlib.sha256(secret.encode()).hexdigest()


def authenticate_agent(db, token, *, write):
    match = TOKEN.fullmatch(token)
    if not match:
        raise HTTPException(401, "Invalid agent credential")
    agent_id, secret = match.groups()
    if write:
        start_write(db)
    agent = db.get(Principal, agent_id)
    digest = hashlib.sha256(secret.encode()).hexdigest()
    if not agent or not hmac.compare_digest(agent.token_digest, digest):
        raise HTTPException(401, "Invalid agent credential")
    if write:
        lock_tenant(db, agent.tenant_id)
        db.refresh(agent)
    owner = db.get(User, agent.owner_id)
    if (not hmac.compare_digest(agent.token_digest, digest) or not agent.active or agent.expires_at <= utcnow()
            or not owner or not owner.is_active or owner.organization_id != agent.tenant_id):
        raise HTTPException(401, "Invalid agent credential")
    return agent


def authenticate_user(db, token, *, roles=None, write=False):
    if write:
        start_write(db)
    email = decode_access_token(token).get("sub")
    if not isinstance(email, str):
        raise HTTPException(401, "Invalid user credential")
    user = db.scalar(select(User).where(User.email == email, User.is_active.is_(True)))
    if user is None:
        raise HTTPException(401, "Invalid user credential")
    if write:
        lock_tenant(db, user.organization_id)
        db.refresh(user)
        if not user.is_active:
            raise HTTPException(401, "Invalid user credential")
    membership = db.get(Membership, user.id)
    if not membership or membership.tenant_id != user.organization_id or (roles and membership.role not in roles):
        raise HTTPException(403, "Governance role required")
    return user, membership.role

