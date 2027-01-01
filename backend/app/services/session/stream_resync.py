"""Where a reconnecting chat resumes when its cursor may no longer fit the session's event log."""

from __future__ import annotations

import logging

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import SessionEvent

logger = logging.getLogger(__name__)

LOG_START = "0" * 12  # before the first event, in the stored cursor format


async def resume_position(db: AsyncSession, session_id: str, cursor: str,
                          event_id: str | None = None) -> str:
    # After a restore the log may have caught up and reused an index for a different event.
    if event_id and cursor != LOG_START:
        saved = await db.scalar(select(SessionEvent.id).where(
            SessionEvent.session_id == session_id, SessionEvent.event_index == cursor))
        return cursor if saved == event_id else LOG_START
    # Every event type counts: they share one numbering, and a filtered head would reset a cursor that still fits.
    head = (await db.execute(
        select(func.max(SessionEvent.event_index)).where(SessionEvent.session_id == session_id)
    )).scalar_one_or_none() or LOG_START
    if cursor <= head:
        return cursor
    logger.info("session_stream.resync reason=cursor_ahead_of_log session=%s", session_id)
    return LOG_START


__all__ = ["LOG_START", "resume_position"]
