"""End gateway sessions that lost their presence without an ending."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import ColumnElement, exists, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.functions import coalesce

from ...models import AgentPresence, DeviceJob, Session, ToolCall, UsageEvent
from ..agent_presence.entries import PRESENCE_RETENTION
from ..gateway_contract.agent import EXTERNAL_AGENT_TYPE, GATEWAY_EXTERNAL_SOURCE, SESSION_KEY_METADATA
from .job_mode import gateway_job
from .session_lapse import PRESENCE_MISSING, end_unconfirmed
from .session_lease import release_claims

SWEEP_LIMIT = 500


def _orphaned(cutoff: datetime) -> list[ColumnElement[Any]]:
    session_key = Session.metadata_[SESSION_KEY_METADATA].as_string()
    return [
        Session.agent_type == EXTERNAL_AGENT_TYPE,
        Session.metadata_["external_source"].as_string() == GATEWAY_EXTERNAL_SOURCE,
        session_key.is_not(None),
        Session.status == "active",
        Session.ended_at.is_(None),
        Session.started_at < cutoff,
        coalesce(Session.last_activity_at, Session.started_at) < cutoff,
        ~exists().where(or_(AgentPresence.session_id == Session.id, AgentPresence.session_key == session_key)),
        # A launcher that never registered a presence is known only by its calls.
        ~exists().where(UsageEvent.session_id == Session.id, UsageEvent.created_at >= cutoff),
        ~exists().where(ToolCall.session_id == Session.id, ToolCall.created_at >= cutoff),
    ]


async def end_orphaned_sessions(db: AsyncSession, now: datetime) -> None:
    orphans = (
        select(Session)
        .where(*_orphaned(now - PRESENCE_RETENTION))
        .order_by(Session.started_at)
        .limit(SWEEP_LIMIT)
        .with_for_update(skip_locked=True)
    )
    for session in (await db.execute(orphans)).scalars().all():
        job = await gateway_job(db, session)
        if job is not None and job.status in DeviceJob.BUSY_STATUSES:
            continue
        await release_claims(db, str(session.metadata_[SESSION_KEY_METADATA]))
        end_unconfirmed(session, now, PRESENCE_MISSING)
    await db.flush()


__all__ = ["end_orphaned_sessions"]
