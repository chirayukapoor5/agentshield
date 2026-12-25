"""Optional consent-based, pseudonymous study. No tool execution takes place."""

from collections import Counter
import hashlib
from random import SystemRandom
import secrets
from statistics import median
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from app.core.config import settings

from .api import DB, GovernanceRoute, Token
from .auth import authenticate_user
from .gateway import start_write, utcnow
from .models import StudyAnswer, StudySession
from .schemas import Input, Review
from .study_cases import CASES

VERSION = "2026-12-v1"
router = APIRouter(prefix="/governance/study", tags=["review study"], route_class=GovernanceRoute)


class Consent(Input):
    consent_version: Literal["2026-12-v1"]
    agreed: Literal[True]


def require_enabled():
    if not settings.GOVERNANCE_STUDY_ENABLED:
        raise HTTPException(404, "Study is not enabled")


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def session(db, token):
    require_enabled()
    start_write(db)
    item = db.scalar(select(StudySession).where(StudySession.token_digest == digest(token)).with_for_update())
    if not item or item.withdrawn_at:
        raise HTTPException(404, "Study session unavailable")
    return item


@router.post("/consent", status_code=201)
def consent(payload: Consent, db: DB):
    require_enabled()
    random = SystemRandom()
    token = secrets.token_urlsafe(32)
    plan = list(CASES)
    random.shuffle(plan)
    row = StudySession(id=str(uuid4()), token_digest=digest(token), consent_version=payload.consent_version,
                       condition=random.choice(["basic", "context"]), plan=plan, consented_at=utcnow())
    db.add(row)
    db.commit()
    return {"study_token": token, "participant_code": row.id, "total": len(plan)}


@router.post("/next")
def next_case(db: DB, token: Token):
    row = session(db, token)
    answers = list(db.scalars(select(StudyAnswer).where(StudyAnswer.session_id == row.id)
                             .order_by(StudyAnswer.position)))
    position = sum(answer.decided_at is not None for answer in answers)
    if position == len(row.plan):
        return {"complete": True, "total": position}
    key = row.plan[position]
    if len(answers) == position:
        db.add(StudyAnswer(session_id=row.id, position=position, case_id=key, shown_at=utcnow()))
        db.commit()
    case = CASES[key]
    return {"complete": False, "position": position, "total": len(row.plan),
            **{field: case[field] for field in ("title", "proposal", "effect")},
            "evidence": case["evidence"] if row.condition == "context" else None}


@router.post("/answers/{position}")
def answer(position: int, payload: Review, db: DB, token: Token):
    row = session(db, token)
    item = db.get(StudyAnswer, (row.id, position))
    if item is None or item.decided_at:
        raise HTTPException(409, "Study response unavailable")
    now = utcnow()
    waiting = (now - item.shown_at).total_seconds()
    if payload.reviewer_seconds is not None and payload.reviewer_seconds > waiting + 1:
        raise HTTPException(422, "Active time exceeds elapsed time")
    item.decided_at = now
    item.active_seconds = payload.reviewer_seconds
    item.decision = payload.decision
    item.reason = payload.reason
    if position + 1 == len(row.plan):
        row.completed_at = now
    db.commit()
    return {"complete": bool(row.completed_at)}


@router.post("/withdraw")
def withdraw(db: DB, token: Token):
    row = session(db, token)
    row.withdrawn_at = utcnow()
    db.commit()
    return {"withdrawn": True}


@router.get("/summary")
def summary(db: DB, token: Token):
    authenticate_user(db, token, roles={"admin"})
    counts = Counter()
    groups = []
    for condition in ("basic", "context"):
        participants = list(db.scalars(select(StudySession).where(
            StudySession.condition == condition, StudySession.withdrawn_at.is_(None),
        )))
        completed_ids = [row.id for row in participants if row.completed_at]
        counts[condition] = len(participants)
        if len(completed_ids) < 3:
            groups.append({"condition": condition, "consented": len(participants), "completed": len(completed_ids),
                           "metrics": None})
            continue
        answers = list(db.scalars(select(StudyAnswer).where(StudyAnswer.session_id.in_(completed_ids))))
        active = [row.active_seconds for row in answers if row.active_seconds is not None]
        groups.append({
            "condition": condition, "consented": len(participants), "completed": len(completed_ids),
            "metrics": {
                "decision_count": len(answers),
                "correct_decisions": sum(row.decision == CASES[row.case_id]["decision"] for row in answers),
                "meaningful_corrections": sum(row.decision == "request_changes"
                    and CASES[row.case_id]["decision"] == row.decision
                    and CASES[row.case_id]["reason"] == row.reason for row in answers),
                "incorrect_approvals": sum(row.decision == "approve" and CASES[row.case_id]["decision"] != "approve"
                                           for row in answers),
                "unnecessary_rejections": sum(row.decision == "reject" and CASES[row.case_id]["decision"] == "approve"
                                              for row in answers),
                "median_wait_seconds": median((row.decided_at - row.shown_at).total_seconds() for row in answers),
                "active_time_count": len(active), "median_active_seconds": median(active) if active else None,
            },
        })
    return {"source": "consented_participant_study", "enabled": settings.GOVERNANCE_STUDY_ENABLED,
            "consented": sum(counts.values()), "groups": groups}
