from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
import os
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.db.session import get_db
from app.governance.gateway import utcnow
from app.governance.models import Action, Event, MockTicket, PolicyVersion, Principal
from app.governance.seed import initial_policy, provision
from app.main import app

ROOT = "/api/v2/governance"
INCIDENT = {"run_id": 9002, "queue": "ops", "severity": "major"}
PASSWORD = "fixture-only-verification"


def headers(token):
    return {"Authorization": f"Bearer {token}"}


def payload(args=None, *, tool="create_incident", workflow=None, parent=None):
    return {"request_id": str(uuid4()), "workflow_id": workflow or str(uuid4()), "tool": tool,
            "arguments": INCIDENT if args is None else args, "parent_id": parent}


@pytest.fixture
def database(tmp_path, monkeypatch):
    url = os.getenv("GOV_TEST_DATABASE_URL") or f"sqlite:///{(tmp_path / 'governance.db').as_posix()}"
    monkeypatch.setattr(settings, "DATABASE_URL", url)
    config = Config(str(Path(__file__).parents[1] / "alembic.ini"))
    config.set_main_option("script_location", str(Path(__file__).parents[1] / "alembic"))
    command.upgrade(config, "head")
    engine = create_engine(url)
    try:
        yield sessionmaker(bind=engine, autoflush=False)
    finally:
        engine.dispose()


@pytest.fixture
def pilot(database):
    with database.begin() as db:
        setup = provision(db, "test-" + uuid4().hex, PASSWORD)
        other = provision(db, "other-" + uuid4().hex, PASSWORD)

    def override():
        with database() as db:
            yield db

    app.dependency_overrides[get_db] = override
    try:
        with TestClient(app) as client:
            for role in ("admin", "reviewer", "observer"):
                setup[role] = login(client, setup[role])
            other["admin"] = login(client, other["admin"])
            setup["agent"] = headers(setup["agent_token"])
            other["agent"] = headers(other["agent_token"])
            yield client, setup, other
    finally:
        app.dependency_overrides.clear()


def login(client, email):
    response = client.post("/api/v1/auth/login", data={"username": email, "password": PASSWORD})
    assert response.status_code == 200
    return headers(response.json()["access_token"])


def propose(client, who, request=None):
    response = client.post(ROOT + "/actions", json=request or payload(), headers=who["agent"])
    assert response.status_code == 201, response.text
    return response.json()


def decide(client, who, action, decision="approve", reason="verified", role="reviewer"):
    return client.post(ROOT + f"/approvals/{action['id']}/review", json={"decision": decision, "reason": reason},
                       headers=who[role])


def run(client, who, action, args=None):
    return client.post(ROOT + f"/actions/{action['id']}/execute",
                       json={"tool": action["tool"], "arguments": action["arguments"] if args is None else args},
                       headers=who["agent"])


def test_exact_action_single_use_and_resource_deduplication(pilot, database):
    client, who, _ = pilot
    request = payload()
    original = propose(client, who, request)
    assert original["state"] == "pending"
    assert propose(client, who, request)["id"] == original["id"]
    assert run(client, who, original).status_code == 409
    assert decide(client, who, original).status_code == 200
    assert run(client, who, original, {**INCIDENT, "severity": "routine"}).status_code == 409
    assert run(client, who, original).json()["action"]["state"] == "succeeded"
    assert run(client, who, original).status_code == 409
    duplicate = propose(client, who)
    assert decide(client, who, duplicate).status_code == 200
    assert run(client, who, duplicate).status_code == 409
    with database() as db:
        assert db.scalar(select(func.count()).select_from(MockTicket).where(
            MockTicket.tenant_id == who["organization_id"])) == 1
        kinds = set(db.scalars(select(Event.kind).where(Event.tenant_id == who["organization_id"])))
        assert {"policy_evaluated", "approval_created", "execution_succeeded", "execution_failed",
                "duplicate_request", "workaround_blocked"} <= kinds


def test_identity_and_tenant_boundaries(pilot):
    client, who, other = pilot
    assert client.post(ROOT + "/actions", json=payload(), headers=headers("invalid")).status_code == 401
    assert client.post(ROOT + "/actions", json=payload(), headers=who["admin"]).status_code == 401
    assert client.get(ROOT + "/agents", headers=who["agent"]).status_code == 401
    action = propose(client, who)
    assert decide(client, other, action, role="admin").status_code == 404
    assert decide(client, who, action, role="observer").status_code == 403
    assert run(client, other, action).status_code == 404
    assert client.get(ROOT + f"/events?organization={who['organization_id']}", headers=other["admin"]).status_code == 404
    assert client.get(ROOT + "/approvals", headers=other["admin"]).json() == []
    registration = client.post(ROOT + "/agents", json={"label": "read agent", "tools": ["list_ci_runs"]},
                               headers=who["admin"]).json()
    scoped = {**who, "agent": headers(registration["credential"])}
    assert propose(client, scoped)["reason"] == "missing_tool_scope"
    assert run(client, scoped, action).status_code == 404


def test_changes_bind_new_fingerprint_and_cancellation(pilot):
    client, who, _ = pilot
    original = propose(client, who)
    assert decide(client, who, original, "request_changes", "incorrect_queue").status_code == 200
    assert run(client, who, original).status_code == 409
    request = payload({**INCIDENT, "queue": "security"}, workflow=original["workflow_id"], parent=original["id"])
    child = propose(client, who, request)
    assert child["fingerprint"] != original["fingerprint"]
    assert child["state"] == "pending"
    assert client.post(ROOT + f"/actions/{child['id']}/cancel", headers=who["agent"]).json()["state"] == "cancelled"
    assert decide(client, who, child).status_code == 409


def test_expiry_and_escalation(pilot, database):
    client, who, _ = pilot
    action = propose(client, who)
    with database.begin() as db:
        db.get(Action, action["id"]).escalate_at = utcnow() - timedelta(seconds=1)
    assert decide(client, who, action).json()["detail"] == "escalated_to_admin"
    assert decide(client, who, action, role="admin").status_code == 200
    with database.begin() as db:
        db.get(Action, action["id"]).expires_at = utcnow() - timedelta(seconds=1)
    assert run(client, who, action).json()["detail"] == "state_expired"
    assert {row["kind"] for row in client.get(ROOT + "/events", headers=who["admin"]).json()} >= {
        "approval_escalated", "approval_expired",
    }


def test_default_deny_conflicting_policies_and_revocations(pilot, database):
    client, who, _ = pilot
    action = propose(client, who)
    assert decide(client, who, action).status_code == 200
    assert client.post(ROOT + "/policies/1/revoke", headers=who["admin"]).status_code == 200
    assert run(client, who, action).json()["detail"] == "policy_changed"
    assert propose(client, who)["reason"] == "no_active_policy"
    with database.begin() as db:
        db.delete(db.get(PolicyVersion, (who["organization_id"], 1)))
    assert propose(client, who)["reason"] == "no_active_policy"
    config = initial_policy().model_dump(mode="json")
    config["rules"].append({"id": "deny_ops", "tool": "create_incident", "effect": "DENY", "resource": "ops"})
    assert client.post(ROOT + "/policies", json=config, headers=who["admin"]).status_code == 201
    denied = propose(client, who)
    assert denied["state"] == "denied" and denied["rule_id"] == "deny_ops"
    with database.begin() as db:
        db.get(PolicyVersion, (who["organization_id"], 1)).expires_at = utcnow() - timedelta(seconds=1)
    assert propose(client, who)["reason"] == "no_active_policy"


def test_concurrent_review_and_execution(pilot):
    client, who, _ = pilot
    action = propose(client, who)
    with ThreadPoolExecutor(4) as pool:
        assert sorted(pool.map(lambda _: decide(client, who, action).status_code, range(4))) == [200, 409, 409, 409]
        assert sorted(pool.map(lambda _: run(client, who, action).status_code, range(4))) == [200, 409, 409, 409]


def test_audit_failure_rolls_back_ticket_and_recovers(pilot, database, monkeypatch):
    client, who, _ = pilot
    action = propose(client, who)
    assert decide(client, who, action).status_code == 200
    from app.governance import gateway
    original = gateway.emit

    def fail_result(db, kind, now, actor, **fields):
        if kind == "execution_succeeded":
            db.execute(text("INSERT INTO missing_audit_target VALUES (1)"))
        return original(db, kind, now, actor, **fields)

    with monkeypatch.context() as patch:
        patch.setattr(gateway, "emit", fail_result)
        assert run(client, who, action).status_code == 503
    with database() as db:
        assert db.get(Action, action["id"]).state == "approved"
        assert db.scalar(select(MockTicket.id).where(MockTicket.action_id == action["id"])) is None
    assert run(client, who, action).status_code == 200


def test_append_only_audit_and_redaction(pilot, database):
    client, who, _ = pilot
    secret = "private-fixture-do-not-store"
    denied = propose(client, who, payload({**INCIDENT, "secret": secret}))
    assert denied["state"] == "denied" and denied["arguments"] == {}
    invalid = client.post(ROOT + "/actions", json={**payload(), "unexpected": secret}, headers=who["agent"])
    assert invalid.status_code == 422 and secret not in invalid.text
    assert client.post(ROOT + "/actions", json=payload({"oversized": "a" * 9000}), headers=who["agent"]).status_code == 413
    audit = client.get(ROOT + "/events", headers=who["admin"])
    assert secret not in audit.text and who["agent_token"] not in audit.text
    for sql in ("UPDATE gov_events SET kind = 'changed' WHERE action_id = :id",
                "DELETE FROM gov_events WHERE action_id = :id"):
        with database() as db, pytest.raises(DBAPIError):
            db.execute(text(sql), {"id": denied["id"]})


def test_real_mcp_execution_and_metrics(pilot):
    client, who, _ = pilot
    action = propose(client, who, payload({"run_id": 9002}, tool="get_test_summary"))
    result = run(client, who, action)
    assert result.status_code == 200, result.text
    assert result.json()["result"]["report"]["failed"] == 1
    assert result.json()["result"]["is_fixture"] is True
    assert "failed_tests" not in result.json()["result"]["report"]
    metrics = client.get(ROOT + "/analytics?workflow=" + action["workflow_id"], headers=who["admin"]).json()
    assert metrics["requests"] == 1 and metrics["execution_successes"] == 1
    assert metrics["meaningful_intervention_rate"]["value"] is None
    assert metrics["reviewer_seconds"] is None


def test_agent_owner_cannot_review_and_credential_expires(pilot, database):
    client, who, _ = pilot
    registration = client.post(ROOT + "/agents", json={"label": "own agent", "tools": ["create_incident"]},
                               headers=who["admin"]).json()
    scoped = {**who, "agent": headers(registration["credential"])}
    own = propose(client, scoped)
    assert decide(client, who, own, role="admin").status_code == 403
    with database.begin() as db:
        db.get(Principal, registration["id"]).expires_at = utcnow() - timedelta(seconds=1)
    assert run(client, scoped, own).status_code == 401

