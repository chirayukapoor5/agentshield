"""Independently authenticated ticketing service for the fictional pilot."""

from contextlib import contextmanager
import hashlib
import hmac
import json
import os
from pathlib import Path
import sqlite3
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from .schemas import CreateIncident

app = FastAPI(title="AgentShield independent ticket sandbox", docs_url=None, redoc_url=None, openapi_url=None)

DDL = """
CREATE TABLE IF NOT EXISTS receipts (
    tenant INTEGER NOT NULL,
    action TEXT NOT NULL,
    digest TEXT NOT NULL,
    receipt_id TEXT NOT NULL UNIQUE,
    outcome TEXT NOT NULL,
    ticket_id TEXT,
    run_id INTEGER NOT NULL,
    queue TEXT NOT NULL,
    severity TEXT NOT NULL,
    PRIMARY KEY (tenant, action)
);
CREATE UNIQUE INDEX IF NOT EXISTS one_ticket_per_run
    ON receipts (tenant, run_id) WHERE ticket_id IS NOT NULL;
"""


class TicketRequest(CreateIncident):
    tenant: Annotated[int, Field(strict=True, gt=0)]
    action: UUID


class Receipt(BaseModel):
    model_config = ConfigDict(extra="forbid")
    receipt_id: UUID
    tenant: int
    action: UUID
    outcome: Literal["created", "duplicate_incident", "failed_run_required"]
    ticket_id: UUID | None


def authorize(authorization: Annotated[str | None, Header()] = None):
    key_path = os.environ.get("GOVERNANCE_SANDBOX_KEY_FILE")
    if not key_path:
        raise HTTPException(503, "Sandbox credentials unavailable")
    try:
        key = Path(key_path).read_text(encoding="utf-8").strip()
    except OSError:
        raise HTTPException(503, "Sandbox credentials unavailable") from None
    if len(key) < 32 or not hmac.compare_digest(
        (authorization or "").encode(), f"Bearer {key}".encode(),
    ):
        raise HTTPException(401, "Sandbox credential required")


@contextmanager
def connection():
    path = os.environ.get("TICKET_SANDBOX_DATABASE", "ticket-sandbox.db")
    db = sqlite3.connect(path, timeout=1.5)
    db.row_factory = sqlite3.Row
    try:
        db.executescript(DDL)
        with db:
            yield db
    except sqlite3.Error:
        raise HTTPException(503, "Sandbox storage unavailable") from None
    finally:
        db.close()


def result(row):
    return {field: row[field] for field in Receipt.model_fields}


@app.get("/health")
def health():
    with connection() as db:
        db.execute("SELECT 1 FROM receipts LIMIT 1")
    return {"status": "ok"}


@app.post("/tickets", response_model=Receipt, dependencies=[Depends(authorize)])
def ticket(payload: TicketRequest, idempotency_key: Annotated[UUID, Header()]):
    if idempotency_key != payload.action:
        raise HTTPException(422, "Action and idempotency key must match")
    action = str(payload.action)
    digest = hashlib.sha256(json.dumps(payload.model_dump(mode="json"), sort_keys=True).encode()).hexdigest()
    with connection() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT * FROM receipts WHERE tenant = ? AND action = ?", (payload.tenant, action)).fetchone()
        if row:
            if row["digest"] != digest:
                raise HTTPException(409, "Idempotency key has different arguments")
            return result(row)
        exists = db.execute(
            "SELECT 1 FROM receipts WHERE tenant = ? AND run_id = ? AND ticket_id IS NOT NULL",
            (payload.tenant, payload.run_id),
        ).fetchone()
        outcome = ("failed_run_required" if payload.run_id != 9002
                   else "duplicate_incident" if exists else "created")
        ticket_id = str(uuid4()) if outcome == "created" else None
        receipt_id = str(uuid4())
        db.execute(
            """INSERT INTO receipts (tenant, action, digest, receipt_id, outcome, ticket_id, run_id, queue, severity)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (payload.tenant, action, digest, receipt_id, outcome, ticket_id,
             payload.run_id, payload.queue, payload.severity),
        )
        return {"receipt_id": receipt_id, "tenant": payload.tenant, "action": action,
                "outcome": outcome, "ticket_id": ticket_id}


@app.get("/receipts/{tenant}/{action}", response_model=Receipt, dependencies=[Depends(authorize)])
def receipt(tenant: int, action: UUID):
    with connection() as db:
        row = db.execute(
            "SELECT * FROM receipts WHERE tenant = ? AND action = ?", (tenant, str(action)),
        ).fetchone()
        if row is None:
            raise HTTPException(404, "Receipt unavailable")
        return result(row)


@app.get("/tickets/{tenant}", response_model=list[Receipt], dependencies=[Depends(authorize)])
def ticket_receipts(tenant: int):
    with connection() as db:
        return [result(row) for row in db.execute(
            "SELECT * FROM receipts WHERE tenant = ? AND ticket_id IS NOT NULL ORDER BY receipt_id LIMIT 100",
            (tenant,),
        )]
