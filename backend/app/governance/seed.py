"""Provision a local pilot tenant and display its single-use credential issuance."""

import argparse
import getpass
import json
from datetime import timedelta
from uuid import uuid4

from sqlalchemy import select

from app.core.config import settings
from app.core.security import hash_password
from app.db.session import SessionLocal
from app.models.models import Organization, User

from .auth import credential
from .gateway import emit, utcnow
from .models import Membership, PolicyVersion, Principal
from .policy import MODELS
from .schemas import PolicyInput

TOOL_NAMES = list(MODELS)


def initial_policy(strategy="context_aware", ttl=900, escalation=300):
    return PolicyInput(
        strategy=strategy, approval_ttl_seconds=ttl, escalation_seconds=escalation,
        rules=[{"id": tool, "tool": tool, "effect": "ALLOW"} for tool in TOOL_NAMES],
    )


def provision(db, slug, password, *, strategy="context_aware", ttl=900, escalation=300):
    if db.scalar(select(Organization.id).where(Organization.slug == slug)):
        raise ValueError("This pilot organization already exists. Use a new slug.")
    now = utcnow()
    org = Organization(name=f"Pilot {slug}", slug=slug)
    db.add(org)
    db.flush()
    users = {}
    password_hash = hash_password(password)
    for role in ("admin", "reviewer", "observer"):
        users[role] = User(organization_id=org.id, email=f"{role}@{slug}.example.com", full_name=f"Pilot {role}",
                           password_hash=password_hash, is_active=True)
    db.add_all(users.values())
    db.flush()
    db.add_all(Membership(user_id=user.id, tenant_id=org.id, role=role) for role, user in users.items())
    agent_id = str(uuid4())
    token, digest = credential(agent_id)
    db.add(Principal(id=agent_id, tenant_id=org.id, owner_id=users["observer"].id, label="ci triage",
                     token_digest=digest, tools=TOOL_NAMES, active=True, expires_at=now + timedelta(hours=24)))
    policy = initial_policy(strategy, ttl, escalation)
    db.add(PolicyVersion(tenant_id=org.id, version=1, strategy=policy.strategy,
                         rules=[rule.model_dump(mode="json") for rule in policy.rules],
                         approval_ttl_seconds=ttl, escalation_seconds=escalation,
                         revoked=False, created_at=now))
    emit(db, "pilot_provisioned", now, "system", tenant=org.id, policy_version=1)
    return {"organization_id": org.id, "agent_id": agent_id, "agent_token": token,
            **{role: user.email for role, user in users.items()}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--slug", default="local-ci")
    args = parser.parse_args()
    if settings.APP_ENV != "development":
        parser.error("Seeding is available only in the development profile")
    if not args.slug.isascii() or not args.slug.replace("-", "").isalnum() or len(args.slug) > 40:
        parser.error("Use a short alphanumeric slug with optional hyphens")
    password = getpass.getpass("Set a local pilot password (12–72 bytes): ")
    if not 12 <= len(password.encode()) <= 72:
        parser.error("Use a password of 12–72 bytes")
    try:
        with SessionLocal.begin() as db:
            result = provision(db, args.slug.lower(), password)
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()

