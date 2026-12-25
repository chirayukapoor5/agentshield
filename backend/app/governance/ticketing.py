"""The isolated ticket executor shares the gateway transaction and has no network client."""

from uuid import uuid4

from sqlalchemy import select

from .models import MockTicket


class ExecutionError(Exception):
    """A controlled failure whose code can be recorded in audit."""


def create_ticket(db, action, now):
    arguments = action.arguments
    previous = db.scalar(select(MockTicket.id).where(
        MockTicket.tenant_id == action.tenant_id, MockTicket.run_id == arguments["run_id"],
    ))
    if previous:
        raise ExecutionError("duplicate_incident")
    ticket = MockTicket(
        id=str(uuid4()), tenant_id=action.tenant_id, action_id=action.id,
        run_id=arguments["run_id"], queue=arguments["queue"], severity=arguments["severity"], created_at=now,
    )
    db.add(ticket)
    db.flush()
    return {"ticket_id": ticket.id}

