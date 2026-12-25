from datetime import timedelta
import sqlite3

from fastapi.testclient import TestClient

from app.core.config import settings
from app.governance import dispatch, sandbox
from app.governance.downstream import OutcomeUnknown
from app.governance.gateway import utcnow
from app.governance.models import Action, MockTicket
from test_governance import ROOT, decide, pilot, database, propose, run  # noqa: F401


def set_up_sandbox(tmp_path, monkeypatch, *, lose_after_commit=False, lose_before_commit=False):
    key_path = tmp_path / "key"
    key = "generated-sandbox-test-key-for-local-verification"
    key_path.write_text(key, encoding="utf-8")
    tickets = tmp_path / "independent.db"
    monkeypatch.setenv("GOVERNANCE_SANDBOX_KEY_FILE", str(key_path))
    monkeypatch.setenv("TICKET_SANDBOX_DATABASE", str(tickets))
    monkeypatch.setattr(settings, "GOVERNANCE_SANDBOX_URL", "http://ticketing:8100")
    downstream = TestClient(sandbox.app)
    assert downstream.get("/health").status_code == 200
    assert downstream.post("/tickets", json={}).status_code == 401

    class TestSandboxClient:
        def exchange(self, action, *, lookup=False):
            headers = {"Authorization": f"Bearer {key}", "Idempotency-Key": action.id}
            if lookup:
                response = downstream.get(f"/receipts/{action.tenant_id}/{action.id}", headers=headers)
                if response.status_code == 404:
                    return None
            else:
                if lose_before_commit:
                    raise OutcomeUnknown("sandbox_timeout")
                response = downstream.post("/tickets", headers=headers, json={
                    "action": action.id, "tenant": action.tenant_id, **action.arguments,
                })
                if lose_after_commit:
                    raise OutcomeUnknown("sandbox_timeout")
            response.raise_for_status()
            return sandbox.Receipt.model_validate(response.json())

    monkeypatch.setattr(dispatch, "SandboxClient", TestSandboxClient)
    return tickets


def ticket_count(path):
    with sqlite3.connect(path) as db:
        return db.execute("SELECT COUNT(*) FROM receipts WHERE ticket_id IS NOT NULL").fetchone()[0]


def test_timeout_after_independent_commit_reconciles_exactly_once(pilot, database, tmp_path, monkeypatch):
    client, who, _ = pilot
    downstream = set_up_sandbox(tmp_path, monkeypatch, lose_after_commit=True)
    action = propose(client, who)
    assert run(client, who, action).status_code == 409
    assert ticket_count(downstream) == 0
    assert decide(client, who, action).status_code == 200
    first = run(client, who, action)
    assert first.status_code == 202, first.text
    assert first.json()["action"]["state"] == "dispatch_pending"
    assert ticket_count(downstream) == 1
    with database() as db:
        assert db.get(MockTicket, "missing") is None
        assert db.get(Action, action["id"]).state == "dispatch_pending"
    reconciled = client.post(ROOT + f"/actions/{action['id']}/reconcile", headers=who["agent"])
    assert reconciled.status_code == 200, reconciled.text
    assert reconciled.json()["result"]["receipt_id"]
    assert reconciled.json()["action"]["state"] == "succeeded"
    assert run(client, who, action).status_code == 409
    assert ticket_count(downstream) == 1
    events = client.get(ROOT + "/events", headers=who["admin"]).json()
    assert {"execution_dispatched", "execution_outcome_unknown", "execution_reconciled", "execution_succeeded"} <= {
        row["kind"] for row in events
    }


def test_expired_and_unauthorized_requests_have_no_downstream_effect(pilot, database, tmp_path, monkeypatch):
    client, who, other = pilot
    downstream = set_up_sandbox(tmp_path, monkeypatch)
    action = propose(client, who)
    assert decide(client, who, action).status_code == 200
    assert run(client, other, action).status_code == 404
    with database.begin() as db:
        db.get(Action, action["id"]).expires_at = utcnow() - timedelta(seconds=1)
    assert run(client, who, action).json()["detail"] == "state_expired"
    assert ticket_count(downstream) == 0


def test_retry_after_ambiguous_dispatch_respects_revocation(pilot, tmp_path, monkeypatch):
    client, who, _ = pilot
    downstream = set_up_sandbox(tmp_path, monkeypatch, lose_before_commit=True)
    action = propose(client, who)
    assert decide(client, who, action).status_code == 200
    assert run(client, who, action).status_code == 202
    assert client.post(ROOT + "/policies/1/revoke", headers=who["admin"]).status_code == 200
    check = client.post(ROOT + f"/actions/{action['id']}/reconcile?retry=true", headers=who["agent"])
    assert check.status_code == 202
    assert "dispatch_retry_blocked" in {row["kind"] for row in client.get(ROOT + "/events", headers=who["admin"]).json()}
    assert ticket_count(downstream) == 0
