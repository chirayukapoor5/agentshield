from fastapi.testclient import TestClient

from app.core.config import settings
from app.db.session import get_db
from app.governance.models import StudyAnswer, StudySession
from app.main import app
from test_governance import database  # noqa: F401

STUDY = "/api/v2/governance/study"


def test_consent_choices_idempotent_display_and_withdrawal(database, monkeypatch):
    def override():
        with database() as db:
            yield db

    app.dependency_overrides[get_db] = override
    try:
        with TestClient(app) as client:
            consent = {"agreed": True, "consent_version": "2026-12-v1"}
            assert client.post(STUDY + "/consent", json=consent).status_code == 404
            monkeypatch.setattr(settings, "GOVERNANCE_STUDY_ENABLED", True)
            assert client.post(STUDY + "/consent", json={**consent, "agreed": False}).status_code == 422
            started = client.post(STUDY + "/consent", json=consent)
            assert started.status_code == 201
            detail = started.json()
            headers = {"Authorization": f"Bearer {detail['study_token']}"}
            first = client.post(STUDY + "/next", headers=headers).json()
            assert first["position"] == 0 and "decision" not in first
            assert client.post(STUDY + "/next", headers=headers).json() == first
            assert client.post(STUDY + "/answers/0", headers=headers, json={
                "decision": "request_changes", "reason": "incorrect_queue", "reviewer_seconds": 0.0,
            }).status_code == 200
            assert client.post(STUDY + "/answers/0", headers=headers, json={
                "decision": "approve", "reason": "verified",
            }).status_code == 409
            second = client.post(STUDY + "/next", headers=headers).json()
            assert second["position"] == 1
            assert client.post(STUDY + "/withdraw", headers=headers).json() == {"withdrawn": True}
            assert client.post(STUDY + "/next", headers=headers).status_code == 404
            with database() as db:
                row = db.get(StudySession, detail["participant_code"])
                assert row.withdrawn_at and row.token_digest != detail["study_token"]
                assert db.get(StudyAnswer, (row.id, 0)).decision == "request_changes"
    finally:
        app.dependency_overrides.clear()
