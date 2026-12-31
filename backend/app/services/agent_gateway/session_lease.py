"""Release resources for gateway sessions that went silent."""

from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import not_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import AgentPresence, Session
from ..agent_presence.entries import retained
from ..work_claims.agent_session import session_key_hash
from ..work_claims.session_claims import KIND_GATEWAY_SESSION, RELEASE_SESSION_STOPPED, release_holder_claims
from .engine_keys import can_resume_after_silence
from .presence import stop_presence
from .session_activity import OPEN_FOR
from .session_lapse import PRESENCE_EXPIRED, PRESENCE_REMOVED, end_silent, end_unconfirmed, lapse


async def release_session(db: AsyncSession, session_key: str) -> None:
    await stop_presence(db, session_key)
    await release_claims(db, session_key)


async def release_claims(db: AsyncSession, session_key: str) -> None:
    await release_holder_claims(
        db, kind=KIND_GATEWAY_SESSION, ref_hash=session_key_hash(session_key), reason=RELEASE_SESSION_STOPPED
    )


async def expire_silent_sessions(db: AsyncSession, now: datetime) -> None:
    cutoff = now - OPEN_FOR
    expired = (
        select(AgentPresence, Session)
        .join(Session, Session.id == AgentPresence.session_id)
        .where(
            AgentPresence.stopped_at.is_(None),
            AgentPresence.last_seen_at < cutoff,
            or_(AgentPresence.heartbeat_at.is_(None), AgentPresence.heartbeat_at < cutoff),
            Session.metadata_["heartbeat_lease"].as_boolean().is_(True),
        )
        .order_by(AgentPresence.last_seen_at)
        .with_for_update(skip_locked=True)
    )
    for row, session in (await db.execute(expired)).all():
        if can_resume_after_silence(session.metadata_ or {}):
            lapse(row, session, now)
            continue
        await release_session(db, row.session_key)
        end_silent(session, now)
    await db.flush()


async def end_expired_sessions(db: AsyncSession, now: datetime) -> None:
    expired = (
        select(AgentPresence, Session)
        .join(Session, Session.id == AgentPresence.session_id)
        .where(not_(retained(now)), Session.status == "active", Session.ended_at.is_(None))
        .with_for_update(skip_locked=True)
    )
    for row, session in (await db.execute(expired)).all():
        await release_claims(db, row.session_key)  # the caller deletes the presence; stopping it would retain it
        end_unconfirmed(session, now, PRESENCE_EXPIRED)
    await db.flush()


async def end_removed_sessions(db: AsyncSession, rows: Sequence[AgentPresence], now: datetime) -> None:
    for row in rows:
        await release_claims(db, row.session_key)
    still_open = (
        select(Session)
        .where(Session.id.in_({row.session_id for row in rows if row.session_id}),
               Session.status == "active", Session.ended_at.is_(None))
        .order_by(Session.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    for session in (await db.execute(still_open)).scalars().all():
        end_unconfirmed(session, now, PRESENCE_REMOVED)
    await db.flush()
