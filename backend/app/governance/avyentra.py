"""Avyentra evidence client for the isolated governance pilot."""

from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter
from typing import Annotated, Literal
from urllib.parse import urlsplit
from uuid import UUID

import httpx
from pydantic import BaseModel, Field, ValidationError

from app.core.config import settings
from app.models.models import Organization

Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
Status = Literal["available", "stale", "conflict", "missing_or_inaccessible", "too_broad"]
# The CI fixture defines run 9002 as the failed Checkout test. Inputs cannot
# elect which business policies or service identity govern the incident.
CATEGORIES = ("checkout-escalation", "checkout-incident", "checkout-ownership", "checkout-severity")


class EvidenceError(Exception):
    """Stable connector failure code suitable for an audit event."""


class Reference(BaseModel):
    document_id: Annotated[str, Field(pattern=r"^[a-f0-9]{32}$")]
    version: Annotated[int, Field(ge=1)]
    position: Annotated[int, Field(ge=1)]
    excerpt_sha256: Digest


class Passage(BaseModel):
    reference: Reference
    source: Annotated[str, Field(max_length=180)]
    section: Annotated[str, Field(max_length=1500)] | None
    page: int | None
    excerpt: Annotated[str, Field(max_length=1500)]
    excerpt_truncated: bool
    effective_date: str | None
    expires_on: str | None
    status: Status


class Group(BaseModel):
    category: str
    status: Status
    passages: Annotated[list[Passage], Field(max_length=8)]


class Bundle(BaseModel):
    tenant: str
    role: Literal["reader"]
    trace_id: UUID
    snapshot: Digest
    groups: Annotated[list[Group], Field(max_length=4)]

    def audit_binding(self, requested, elapsed_ms):
        return {
            "requested": requested, "snapshot": self.snapshot, "trace_id": str(self.trace_id),
            "latency_ms": elapsed_ms, "statuses": {group.category: group.status for group in self.groups},
            "references": [passage.reference.model_dump() for group in self.groups for passage in group.passages],
        }


class Verification(BaseModel):
    tenant: str
    role: Literal["reader"]
    trace_id: UUID
    current_snapshot: Digest
    verified: bool
    statuses: dict[str, Status]


def configured(db, tenant_id):
    return bool(settings.GOVERNANCE_AVYENTRA_TENANT_SLUG
                and db.get(Organization, tenant_id).slug == settings.GOVERNANCE_AVYENTRA_TENANT_SLUG)


class AvyentraClient:
    """One independently provisioned reader capability for a mapped tenant."""

    def __init__(self):
        origin = urlsplit(settings.GOVERNANCE_AVYENTRA_URL)
        if (origin.scheme not in {"http", "https"} or not origin.hostname or origin.username or origin.password
                or origin.query or origin.fragment or origin.path not in ("", "/")
                or (origin.scheme == "http" and origin.hostname not in {"127.0.0.1", "localhost", "::1", "avyentra"})
                or not settings.GOVERNANCE_AVYENTRA_WORKSPACE):
            raise EvidenceError("evidence_configuration")
        try:
            self.token = Path(settings.GOVERNANCE_AVYENTRA_KEY_FILE).read_text(encoding="utf-8").strip()
        except (OSError, ValueError):
            raise EvidenceError("evidence_configuration") from None
        if not self.token:
            raise EvidenceError("evidence_configuration")
        self.base = settings.GOVERNANCE_AVYENTRA_URL.rstrip("/")

    def exchange(self, operation, fixture_run, trace, model, **extra):
        if fixture_run != 9002:
            raise EvidenceError("incident_evidence_unavailable")
        started = perf_counter()
        headers = {"Authorization": f"Bearer {self.token}", "X-Trace-Id": str(trace), "Accept-Encoding": "identity"}
        try:
            with httpx.Client(timeout=httpx.Timeout(1.0), trust_env=False, follow_redirects=False) as client:
                with client.stream("POST", f"{self.base}/api/v1/evidence/{operation}", headers=headers,
                                   json={"categories": CATEGORIES, **extra}) as response:
                    response.raise_for_status()
                    body = bytearray()
                    for block in response.iter_raw():
                        if len(body) + len(block) > 400_000 or perf_counter() - started > 2:
                            raise EvidenceError("evidence_response_limit")
                        body.extend(block)
            result = model.model_validate_json(body)
        except httpx.TimeoutException:
            raise EvidenceError("evidence_timeout") from None
        except (httpx.HTTPError, ValidationError, ValueError):
            raise EvidenceError("evidence_unavailable") from None
        if result.tenant != settings.GOVERNANCE_AVYENTRA_WORKSPACE or str(result.trace_id) != str(trace):
            raise EvidenceError("evidence_identity_mismatch")
        return result, round((perf_counter() - started) * 1000, 3)

    def collect(self, run_id, trace):
        bundle, duration = self.exchange("policy", run_id, trace, Bundle)
        if ([group.category for group in bundle.groups] != list(CATEGORIES)
                or any(sha256(item.excerpt.encode()).hexdigest() != item.reference.excerpt_sha256
                       for group in bundle.groups for item in group.passages)):
            raise EvidenceError("evidence_invalid_response")
        return bundle, duration

    def verify(self, run_id, trace, snapshot):
        result, elapsed = self.exchange("verify", run_id, trace, Verification, snapshot=snapshot)
        valid = (result.verified and result.current_snapshot == snapshot
                 and result.statuses == dict.fromkeys(CATEGORIES, "available"))
        return valid, elapsed, result.statuses


def eligible(bundle):
    return all(group.status == "available"
               and any(item.status == "available" for item in group.passages)
               and not any(item.excerpt_truncated for item in group.passages if item.status == "available")
               for group in bundle.groups)


def review_binding(action, reviewer_id):
    """Bind a review to one proposal, reviewer, and evidence snapshot."""
    data = [action.id, reviewer_id, action.fingerprint, action.evidence["snapshot"]]
    return sha256(json.dumps(data, separators=(",", ":")).encode()).hexdigest()
