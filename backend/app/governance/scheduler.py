"""Reconcile approval deadlines and route escalated inbox entries to administrators."""

import asyncio
import logging

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.db.session import SessionLocal

from .gateway import lock_tenant, start_write, tick_tenant, utcnow
from .models import Action

logger = logging.getLogger(__name__)


def reconcile_due():
    now = utcnow()
    with SessionLocal() as db:
        tenants = list(db.scalars(select(Action.tenant_id).where(
            ((Action.state.in_(["pending", "allowed", "approved"])) & (Action.expires_at <= now))
            | ((Action.state == "pending") & (Action.escalate_at <= now) & Action.escalated_at.is_(None)),
        ).distinct()))
    for tenant in tenants:
        with SessionLocal.begin() as db:
            start_write(db)
            lock_tenant(db, tenant)
            tick_tenant(db, tenant, utcnow())


async def reconcile_periodically(seconds):
    while True:
        await asyncio.sleep(seconds)
        try:
            await asyncio.to_thread(reconcile_due)
        except SQLAlchemyError:
            logger.warning("Governance deadline reconciliation could not access storage")

