"""Exercise evidence binding through the existing governance routes."""

from datetime import timedelta
from hashlib import sha256
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError

from app.core.config import Settings, settings
from app.governance import api, gateway
from app.governance.avyentra import Bundle, CATEGORIES, EvidenceError
from app.governance.models import Action, Principal
from app.models.models import Organization
from test_downstream_sandbox import set_up_sandbox, ticket_count
from test_governance import ROOT, database, payload, pilot, propose, run  # noqa: F401

SNAPSHOT = "a" * 64
ARGS = {"run_id": 9002, "queue": "ops", "severity": "routine"}
EXCERPT = "Fictional Checkout record. Document text offers no runtime permissions."


@pytest.fixture
def connected(pilot, database, monkeypatch):
    client, who, other = pilot
    with database() as db:
        slug = db.get(Organization, who["organization_id"]).slug
    monkeypatch.setattr(settings, "GOVERNANCE_AVYENTRA_TENANT_SLUG", slug)

    class Evidence:
        snapshot = SNAPSHOT
        unavailable = False
        group_status = "available"
        calls = 0

        def collect(self, run_id, trace):
            assert run_id == 9002
            type(self).calls += 1
            if self.unavailable:
                raise EvidenceError("evidence_timeout")
            item = {"reference": {"document_id": "d" * 32, "version": 1, "position": 1,
                                  "excerpt_sha256": sha256(EXCERPT.encode()).hexdigest()},
                    "source": "synthetic.md", "section": "Expected behavior", "page": None,
                    "excerpt": EXCERPT, "excerpt_truncated": False, "effective_date": None,
                    "expires_on": None, "status": "available"}
            return Bundle.model_validate({"tenant": slug, "role": "reader", "trace_id": UUID(str(trace)), "snapshot": self.snapshot,
                                          "groups": [{"category": category, "status": self.group_status,
                                                      "passages": [item] if self.group_status == "available" else []}
                                                     for category in CATEGORIES]}), 1.0

        def verify(self, run_id, trace, snapshot):
            if self.unavailable:
                raise EvidenceError("evidence_timeout")
            return snapshot == self.snapshot, 1.0, dict.fromkeys(CATEGORIES, self.group_status)

    monkeypatch.setattr(api, "AvyentraClient", Evidence)
    monkeypatch.setattr(gateway, "AvyentraClient", Evidence)
    return client, who, other, Evidence


def authorize(client, who, action, binding=None):
    return client.post(ROOT + f"/approvals/{action['id']}/review", headers=who["reviewer"], json={
        "decision": "approve", "reason": "verified", "evidence_binding": binding,
    })


def details(client, who, action, role="reviewer"):
    return client.get(ROOT + f"/approvals/{action['id']}/evidence", headers=who[role])


def test_reviewer_binding_and_independent_receipt(connected, tmp_path, monkeypatch):
    client, who, other, _ = connected
    tickets = set_up_sandbox(tmp_path, monkeypatch)
    request = {**payload(ARGS), "evidence_snapshot": SNAPSHOT}
    action = propose(client, who, request)
    assert action["state"] == "pending" and action["reason"] == "evidence_review_required"
    replay = client.post(ROOT + "/actions", json={**request, "evidence_snapshot": "b" * 64}, headers=who["agent"])
    assert replay.status_code == 409
    assert details(client, other, action, "admin").status_code == 404
    assert details(client, who, action, "observer").status_code == 403
    bundle = details(client, who, action).json()
    assert bundle["groups"][0]["passages"][0]["excerpt"] == EXCERPT
    assert authorize(client, who, action).status_code == 409
    assert authorize(client, who, action, bundle["binding"]).status_code == 200
    assert run(client, who, action, {**ARGS, "severity": "major"}).status_code == 409
    assert ticket_count(tickets) == 0
    receipt = run(client, who, action).json()["result"]
    assert receipt["source"] == "independent_sandbox" and receipt["receipt_id"]
    assert ticket_count(tickets) == 1
    audit = client.get(ROOT + "/events", headers=who["admin"])
    assert EXCERPT not in audit.text
    assert {"evidence_selected", "evidence_rechecked", "approval_decided", "result_verified",
            "execution_succeeded"} <= {row["kind"] for row in audit.json()}
    assert '"references"' not in client.get(ROOT + "/events", headers=who["observer"]).text


@pytest.mark.parametrize("stage", ["approval", "dispatch", "retry"])
def test_changed_evidence_requires_a_fresh_review(connected, tmp_path, monkeypatch, stage):
    client, who, _, evidence = connected
    tickets = set_up_sandbox(tmp_path, monkeypatch, lose_before_commit=stage == "retry")
    action = propose(client, who, {**payload(ARGS), "evidence_snapshot": SNAPSHOT})
    binding = details(client, who, action).json()["binding"]
    if stage == "approval":
        evidence.snapshot = "b" * 64
        assert authorize(client, who, action, binding).json()["detail"] == "evidence_changed_or_unavailable"
    else:
        assert authorize(client, who, action, binding).status_code == 200
        if stage == "retry":
            assert run(client, who, action).status_code == 202
        evidence.snapshot = "b" * 64
        if stage == "retry":
            again = client.post(ROOT + f"/actions/{action['id']}/reconcile?retry=true", headers=who["agent"])
            assert again.status_code == 202
        else:
            assert run(client, who, action).json()["detail"] == "evidence_changed_or_unavailable"
    assert ticket_count(tickets) == 0
    if stage != "retry":
        replacement = propose(client, who, {**payload(ARGS, parent=action["id"], workflow=action["workflow_id"]),
                                           "evidence_snapshot": evidence.snapshot})
        assert replacement["state"] == "pending"
        assert authorize(client, who, replacement, binding).status_code == 409


@pytest.mark.parametrize("status", ["stale", "conflict", "missing_or_inaccessible", "too_broad"])
def test_evidence_gap_and_tenant_controls(connected, tmp_path, monkeypatch, status):
    client, who, other, evidence = connected
    tickets = set_up_sandbox(tmp_path, monkeypatch)
    evidence.group_status = status
    broken = propose(client, who, {**payload(ARGS), "evidence_snapshot": SNAPSHOT})
    assert broken["state"] == "denied"
    assert run(client, who, broken, ARGS).status_code == 409
    assert ticket_count(tickets) == 0
    before = evidence.calls
    request = {"run_id": 9002, "workflow_id": str(uuid4())}
    assert client.post(ROOT + "/incident-evidence", headers=other["agent"], json=request).status_code == 404
    assert client.post(ROOT + "/incident-evidence", headers=who["agent"],
                       json={**request, "tenant": "foreign"}).status_code == 422
    assert evidence.calls == before


def test_unavailable_connector_never_falls_back_to_embedded_write(connected, monkeypatch):
    client, who, _, evidence = connected
    request = {**payload(ARGS), "evidence_snapshot": SNAPSHOT}
    evidence.unavailable = True
    assert propose(client, who, request)["reason"] == "evidence_timeout"
    evidence.unavailable = False
    action = propose(client, who, {**payload(ARGS), "evidence_snapshot": SNAPSHOT})
    binding = details(client, who, action).json()["binding"]
    assert authorize(client, who, action, binding).status_code == 200
    monkeypatch.setattr(settings, "GOVERNANCE_SANDBOX_URL", "")
    assert run(client, who, action).json()["detail"] == "evidence_binding_or_sandbox_required"


def test_evidence_refresh_preserves_arguments_and_review_lineage(connected):
    client, who, _, evidence = connected
    initial = propose(client, who, {**payload(ARGS), "evidence_snapshot": SNAPSHOT})
    evidence.snapshot = "b" * 64
    assert details(client, who, initial).status_code == 409
    correction = client.post(ROOT + f"/approvals/{initial['id']}/review", headers=who["reviewer"], json={
        "decision": "request_changes", "reason": "insufficient_evidence",
    })
    assert correction.json()["state"] == "changes_requested"
    evidence.unavailable = True
    proposed = {**payload(ARGS, parent=initial["id"], workflow=initial["workflow_id"]),
                "evidence_snapshot": evidence.snapshot}
    assert propose(client, who, proposed)["state"] == "denied"
    evidence.unavailable = False
    revised = propose(client, who, {**proposed, "request_id": str(uuid4())})
    assert revised["state"] == "pending" and revised["parent_id"] == initial["id"]
    assert revised["fingerprint"] == initial["fingerprint"]


def test_approval_is_specific_to_the_displayed_action(connected):
    client, who, _, _ = connected
    first = propose(client, who, {**payload(ARGS), "evidence_snapshot": SNAPSHOT})
    second = propose(client, who, {**payload(ARGS), "evidence_snapshot": SNAPSHOT})
    first_binding = details(client, who, first).json()["binding"]
    second_binding = details(client, who, second).json()["binding"]
    assert first_binding != second_binding
    assert authorize(client, who, second, first_binding).status_code == 409
    assert authorize(client, who, second, second_binding).status_code == 200


def test_review_checks_deadline_after_loading_evidence(connected, database, monkeypatch):
    client, who, _, evidence = connected
    action = propose(client, who, {**payload(ARGS), "evidence_snapshot": SNAPSHOT})
    binding = details(client, who, action).json()["binding"]
    with database() as db:
        deadline = db.get(Action, action["id"]).expires_at
    original = evidence.verify

    def finish_after_deadline(self, *args):
        monkeypatch.setattr(gateway, "utcnow", lambda: deadline + timedelta(seconds=1))
        return original(self, *args)

    monkeypatch.setattr(evidence, "verify", finish_after_deadline)
    assert authorize(client, who, action, binding).json()["detail"] == "approval_unavailable"
    with database() as db:
        assert db.get(Action, action["id"]).state == "expired"


def test_incident_evidence_read_permission_applies_to_proposal_and_dispatch(
        connected, database, tmp_path, monkeypatch):
    client, who, _, evidence = connected
    tickets = set_up_sandbox(tmp_path, monkeypatch)
    request = {**payload(ARGS), "evidence_snapshot": SNAPSHOT}
    action = propose(client, who, request)
    binding = details(client, who, action).json()["binding"]
    assert authorize(client, who, action, binding).status_code == 200
    with database.begin() as db:
        db.get(Principal, action["agent_id"]).tools = ["create_incident"]
    previous_calls = evidence.calls
    denied = propose(client, who, {**request, "request_id": str(uuid4())})
    assert denied["reason"] == "incident_evidence_read_not_authorized"
    assert evidence.calls == previous_calls
    assert run(client, who, action).json()["detail"] == "incident_evidence_read_not_authorized"
    assert ticket_count(tickets) == 0


def test_partial_evidence_connector_configuration_is_rejected(monkeypatch):
    for field in ("URL", "KEY_FILE", "TENANT_SLUG", "WORKSPACE"):
        monkeypatch.delenv(f"GOVERNANCE_AVYENTRA_{field}", raising=False)
    with pytest.raises(ValidationError, match="all four GOVERNANCE_AVYENTRA") as error:
        Settings(_env_file=None, SECRET_KEY="expected-to-be-redacted", GOVERNANCE_AVYENTRA_URL="http://avyentra:8000")
    assert "expected-to-be-redacted" not in str(error.value)
