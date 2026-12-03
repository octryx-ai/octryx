"""A session's turn ended or was stopped: a child records its task and answer and gives its slot to a queued sibling;
the children's reports go to the parent once none of them runs or waits."""

from __future__ import annotations

import logging

from sqlalchemy.ext.asyncio import AsyncSession

from ....models import Session
from .limits import STATE_CANCELLED, STATE_FAILED, STATE_FINISHED, STATE_RUNNING
from .report import record_result, report_when_done
from .slots import child_task, set_task, start_queued, waits_for_approval

logger = logging.getLogger(__name__)


async def child_turn_ended(db: AsyncSession, session_id: str, *, failed: bool, said: str = "",
                           start_next: bool = True) -> None:
    child = await db.get(Session, session_id)
    task = child_task(child)
    if task is not None and task.get("state") == STATE_RUNNING:
        if not await waits_for_approval(db, child.id):
            ended = STATE_CANCELLED if task.get("cancel_requested") else STATE_FAILED if failed else STATE_FINISHED
            set_task(child, state=ended)
            record_result(child, said)
        if child.parent_session_id and start_next:
            await start_queued(db, child.parent_session_id, user_id=str(child.user_id))
    if task is not None and child.parent_session_id:
        await _report(db, child.parent_session_id)
    await _report(db, session_id)


async def _report(db: AsyncSession, parent_id: str) -> None:
    # A report that cannot start never costs the turn end that triggered it.
    try:
        async with db.begin_nested():
            await report_when_done(db, parent_id)
    except Exception:  # noqa: BLE001 - the turn end stays; the parent reads child_sessions_status
        logger.exception("children.report_failed parent=%s", parent_id)


async def child_stopped(db: AsyncSession, session_id: str, reason: str) -> None:
    child = await db.get(Session, session_id)
    if child_task(child) is not None:
        set_task(child, stopped=reason)


__all__ = ["child_stopped", "child_turn_ended"]
