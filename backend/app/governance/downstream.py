"""Bounded gateway client for the independent ticket sandbox."""

from pathlib import Path
from urllib.parse import urlsplit

import httpx
from pydantic import ValidationError

from app.core.config import settings

from .sandbox import Receipt


class OutcomeUnknown(Exception):
    """The gateway cannot yet determine what the independent service committed."""


class SandboxClient:
    def __init__(self):
        origin = urlsplit(settings.GOVERNANCE_SANDBOX_URL)
        if (origin.scheme != "http" or origin.hostname not in {"127.0.0.1", "localhost", "::1", "ticketing"}
                or origin.username or origin.password or origin.query or origin.fragment or origin.path not in ("", "/")):
            raise OutcomeUnknown("sandbox_configuration")
        try:
            self.key = Path(settings.GOVERNANCE_SANDBOX_KEY_FILE).read_text(encoding="utf-8").strip()
        except (OSError, ValueError):
            raise OutcomeUnknown("sandbox_configuration") from None
        if len(self.key) < 32:
            raise OutcomeUnknown("sandbox_configuration")
        self.base = settings.GOVERNANCE_SANDBOX_URL.rstrip("/")

    def exchange(self, action, *, lookup=False):
        headers = {"Authorization": f"Bearer {self.key}", "Idempotency-Key": action.id}
        try:
            with httpx.Client(timeout=settings.GOVERNANCE_SANDBOX_TIMEOUT_SECONDS, trust_env=False,
                              follow_redirects=False, headers=headers) as client:
                if lookup:
                    response = client.get(f"{self.base}/receipts/{action.tenant_id}/{action.id}")
                    if response.status_code == 404:
                        return None
                else:
                    response = client.post(f"{self.base}/tickets", json={
                        "action": action.id, "tenant": action.tenant_id, **action.arguments,
                    })
                response.raise_for_status()
                record = Receipt.model_validate(response.json())
        except httpx.TimeoutException:
            raise OutcomeUnknown("sandbox_timeout") from None
        except (httpx.HTTPError, ValidationError, ValueError):
            raise OutcomeUnknown("sandbox_receipt_unavailable") from None
        if (str(record.action) != action.id or record.tenant != action.tenant_id
                or (record.outcome == "created") != bool(record.ticket_id)):
            raise OutcomeUnknown("sandbox_receipt_mismatch")
        return record
