from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

ToolName = Literal["list_ci_runs", "get_ci_run", "get_test_summary", "create_incident"]
Strategy = Literal["manual", "risk_based", "context_aware"]
ReviewReason = Literal["verified", "incorrect_severity", "incorrect_queue", "duplicate", "insufficient_evidence"]
Identifier = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_-]{0,47}$")]
RunId = Annotated[int, Field(strict=True, gt=0, le=2_147_483_647)]
EvidenceDigest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class Submit(Input):
    request_id: UUID
    workflow_id: UUID
    parent_id: UUID | None = None
    tool: Annotated[str, Field(max_length=128)]
    arguments: dict
    evidence_snapshot: EvidenceDigest | None = None


class Execution(Input):
    tool: Annotated[str, Field(max_length=128)]
    arguments: dict


class IncidentEvidence(Input):
    workflow_id: UUID
    run_id: RunId


class Review(Input):
    decision: Literal["approve", "reject", "request_changes"]
    reason: ReviewReason
    reviewer_seconds: Annotated[float, Field(strict=True, ge=0, le=3600, allow_inf_nan=False)] | None = None
    evidence_binding: EvidenceDigest | None = None

    @model_validator(mode="after")
    def consistent_reason(self):
        if (self.decision == "approve") != (self.reason == "verified"):
            raise ValueError("Choose a reason appropriate for the decision")
        return self


class AgentInput(Input):
    label: Annotated[str, Field(pattern=r"^[a-z][a-z0-9 -]{1,63}$")]
    tools: Annotated[list[ToolName], Field(min_length=1, max_length=4)]
    lifetime_hours: Annotated[int, Field(strict=True, ge=1, le=720)] = 24


class Rule(Input):
    id: Identifier
    tool: ToolName
    effect: Literal["ALLOW", "REQUIRE_APPROVAL", "DENY"]
    priority: Annotated[int, Field(strict=True, ge=0, le=1000)] = 0
    data: Literal["internal", "restricted"] | None = None
    destination: Literal["ci-fixtures", "mock-ticketing"] | None = None
    resource: Literal["ci", "ops", "security"] | None = None
    agent_id: UUID | None = None
    owner_id: Annotated[int, Field(strict=True, gt=0)] | None = None
    state_changing: bool | None = None
    reversible: bool | None = None


class PolicyInput(Input):
    strategy: Strategy
    rules: Annotated[list[Rule], Field(max_length=50)]
    approval_ttl_seconds: Annotated[int, Field(strict=True, ge=2, le=86400)] = 900
    escalation_seconds: Annotated[int, Field(strict=True, ge=1, le=86399)] | None = 300
    lifetime_hours: Annotated[int, Field(strict=True, ge=1, le=8760)] | None = None

    @model_validator(mode="after")
    def validate_policy(self):
        if len({rule.id for rule in self.rules}) != len(self.rules):
            raise ValueError("Rule IDs must be unique")
        if self.escalation_seconds is not None and self.escalation_seconds >= self.approval_ttl_seconds:
            raise ValueError("Escalation must be scheduled before expiration")
        return self


class ListCI(Input):
    limit: Annotated[int, Field(strict=True, ge=1, le=20)] = 10


class ReadCI(Input):
    run_id: RunId


class CreateIncident(Input):
    run_id: RunId
    queue: Literal["ops", "security"]
    severity: Literal["routine", "major"]


class MembershipInput(Input):
    role: Literal["admin", "reviewer", "observer"]
