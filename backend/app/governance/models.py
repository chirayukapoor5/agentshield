"""Persistent governance records. Legacy scanner models have their own lifecycle."""

from sqlalchemy import (
    Boolean, Column, DateTime, Float, ForeignKey, Index, Integer, JSON, String,
    UniqueConstraint,
)

from app.db.session import Base


class Membership(Base):
    __tablename__ = "gov_memberships"

    user_id = Column(Integer, ForeignKey("users.id"), primary_key=True)
    tenant_id = Column(Integer, ForeignKey("organizations.id"), nullable=False, index=True)
    role = Column(String(16), nullable=False)


class Principal(Base):
    __tablename__ = "gov_agents"

    id = Column(String(36), primary_key=True)
    tenant_id = Column(Integer, ForeignKey("organizations.id"), nullable=False, index=True)
    owner_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    label = Column(String(64), nullable=False)
    token_digest = Column(String(64), nullable=False)
    tools = Column(JSON, nullable=False)
    active = Column(Boolean, nullable=False)
    expires_at = Column(DateTime, nullable=False)


class PolicyVersion(Base):
    __tablename__ = "gov_policies"

    tenant_id = Column(Integer, ForeignKey("organizations.id"), primary_key=True)
    version = Column(Integer, primary_key=True)
    strategy = Column(String(16), nullable=False)
    rules = Column(JSON, nullable=False)
    approval_ttl_seconds = Column(Integer, nullable=False)
    escalation_seconds = Column(Integer, nullable=True)
    expires_at = Column(DateTime, nullable=True)
    revoked = Column(Boolean, nullable=False)
    created_at = Column(DateTime, nullable=False)


class Action(Base):
    __tablename__ = "gov_actions"

    id = Column(String(36), primary_key=True)
    tenant_id = Column(Integer, ForeignKey("organizations.id"), nullable=False)
    agent_id = Column(String(36), ForeignKey("gov_agents.id"), nullable=False)
    request_id = Column(String(36), nullable=False)
    workflow_id = Column(String(36), nullable=False)
    parent_id = Column(String(36), ForeignKey("gov_actions.id"), nullable=True)
    tool = Column(String(48), nullable=False)
    arguments = Column(JSON, nullable=False)
    fingerprint = Column(String(64), nullable=False)
    evidence = Column(JSON, nullable=True)
    state = Column(String(24), nullable=False)
    risk = Column(String(16), nullable=False)
    decision = Column(String(24), nullable=False)
    reason = Column(String(48), nullable=False)
    rule_id = Column(String(48), nullable=True)
    policy_version = Column(Integer, nullable=True)
    created_at = Column(DateTime, nullable=False)
    expires_at = Column(DateTime, nullable=True)
    escalate_at = Column(DateTime, nullable=True)
    escalated_at = Column(DateTime, nullable=True)
    reviewer_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    reviewed_at = Column(DateTime, nullable=True)
    review_reason = Column(String(32), nullable=True)

    __table_args__ = (
        UniqueConstraint("tenant_id", "agent_id", "request_id"),
        Index("ix_gov_actions_inbox", "tenant_id", "state", "created_at"),
    )


class Event(Base):
    __tablename__ = "gov_events"

    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("organizations.id"), nullable=False)
    action_id = Column(String(36), ForeignKey("gov_actions.id"), nullable=True)
    correlation_id = Column(String(36), nullable=False)
    workflow_id = Column(String(36), nullable=True)
    agent_id = Column(String(36), nullable=True)
    actor = Column(String(64), nullable=False)
    risk = Column(String(16), nullable=True)
    policy_version = Column(Integer, nullable=True)
    kind = Column(String(48), nullable=False)
    at = Column(DateTime, nullable=False)
    data = Column(JSON, nullable=False)

    __table_args__ = (
        Index("ix_gov_events_timeline", "tenant_id", "at", "id"),
        Index("ix_gov_events_workflow", "tenant_id", "workflow_id", "id"),
    )


class MockTicket(Base):
    __tablename__ = "gov_mock_tickets"

    id = Column(String(36), primary_key=True)
    tenant_id = Column(Integer, ForeignKey("organizations.id"), nullable=False)
    action_id = Column(String(36), ForeignKey("gov_actions.id"), nullable=False, unique=True)
    run_id = Column(Integer, nullable=False)
    severity = Column(String(16), nullable=False)
    queue = Column(String(16), nullable=False)
    created_at = Column(DateTime, nullable=False)

    __table_args__ = (UniqueConstraint("tenant_id", "run_id"),)


class StudySession(Base):
    __tablename__ = "gov_study_sessions"

    id = Column(String(36), primary_key=True)
    token_digest = Column(String(64), unique=True, nullable=False)
    consent_version = Column(String(16), nullable=False)
    condition = Column(String(16), nullable=False)
    plan = Column(JSON, nullable=False)
    consented_at = Column(DateTime, nullable=False)
    completed_at = Column(DateTime)
    withdrawn_at = Column(DateTime)


class StudyAnswer(Base):
    __tablename__ = "gov_study_answers"

    session_id = Column(String(36), ForeignKey("gov_study_sessions.id"), primary_key=True)
    position = Column(Integer, primary_key=True)
    case_id = Column(String(48), nullable=False)
    shown_at = Column(DateTime, nullable=False)
    decided_at = Column(DateTime)
    active_seconds = Column(Float)
    decision = Column(String(24))
    reason = Column(String(32))
