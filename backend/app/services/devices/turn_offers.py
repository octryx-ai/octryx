"""Turns the platform offered on its own, in the session's event log: stored in the caller's transaction, published to
open chats after its commit, and replayed from a cursor to a chat that reconnects."""

from __future__ import annotations

import asyncio
import logging
import uuid
from typing import Any

from octryx_workflow import EventStream
from sqlalchemy import event, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import DeviceJob, Session, SessionEvent
from ..session_contracts.live_stream import session_stream_manager
from .job_state import serialize_job

logger = logging.getLogger(__name__)

EVENT_TURN_OFFERED = "turn_offered"
CURSOR_DIGITS = 12  # zero-padded, so the stored text sorts like the number
_PENDING_KEY = "workflow_continuation_offered"
OFFER_STREAM = EventStream(uuid.UUID("6f0c2f0e-3a51-4d0b-9f55-0d1f6f3f7a10"), CURSOR_DIGITS)
_publishing: set[asyncio.Task] = set()  # the loop itself keeps only weak references to its tasks


def parse_cursor(raw: str) -> str | None:
    return OFFER_STREAM.cursor(raw)


async def record_turn_offer(db: AsyncSession, job: DeviceJob) -> SessionEvent:
    # One id per turn: offering the same turn again finds the stored event.
    event_id = OFFER_STREAM.event_id(f"{job.id}:{job.turn_id or ''}")
    # The session's row lock orders the cursors by commit: a reader never passes one that is still uncommitted.
    await db.execute(select(Session.id).where(Session.id == job.session_id).with_for_update(key_share=True))
    known = await db.get(SessionEvent, event_id)
    if known is not None:
        return known
    last = (await db.execute(select(func.max(SessionEvent.event_index)).where(
        SessionEvent.session_id == job.session_id))).scalar_one_or_none()
    row = SessionEvent(id=event_id, session_id=job.session_id, event_type=EVENT_TURN_OFFERED, actor="system",
                       trigger="platform_turn", event_index=OFFER_STREAM.next_cursor(last),
                       details={"job_id": job.id, "turn_id": job.turn_id, "device_id": job.device_id})
    db.add(row)
    await db.flush()
    _publish_after_commit(db, row, _payload(row, job))
    return row


async def replay_turn_offers(db: AsyncSession, session_id: str, *, after: str) -> list[dict[str, Any]]:
    # Select the latest offer per job before loading payloads. A global limit can hide older jobs.
    job_id = SessionEvent.details["job_id"].as_string()
    latest = (
        select(job_id.label("job_id"), func.max(SessionEvent.event_index).label("cursor"))
        .where(SessionEvent.session_id == session_id, SessionEvent.event_type == EVENT_TURN_OFFERED,
               SessionEvent.event_index > after)
        .group_by(job_id).subquery()
    )
    rows = await db.execute(
        select(SessionEvent, DeviceJob)
        .join(latest, (SessionEvent.event_index == latest.c.cursor) & (job_id == latest.c.job_id))
        .join(DeviceJob, DeviceJob.id == latest.c.job_id)
        .where(SessionEvent.session_id == session_id, DeviceJob.session_id == session_id,
               SessionEvent.event_type == EVENT_TURN_OFFERED)
        .order_by(SessionEvent.event_index).execution_options(populate_existing=True)
    )
    payloads: list[dict[str, Any]] = []
    for row, job in rows:
        details = row.details or {}
        # An idle job can be reused for a later, manually started turn.
        if details.get("turn_id") and details["turn_id"] != job.turn_id:
            continue
        # An offer queued without a runner gets its turn id on the first assignment.
        if not details.get("turn_id") and job.turn_count > 1:
            continue
        if details.get("device_id") and details["device_id"] != job.device_id:
            logger.warning("turn_offers.replay_denied reason=device_mismatch job=%s", job.id)
            continue
        payloads.append(_payload(row, job))
    return payloads


def _payload(row: SessionEvent, job: DeviceJob) -> dict[str, Any]:
    return {"job": serialize_job(job), "eventType": EVENT_TURN_OFFERED, "cursor": row.event_index, "eventId": row.id}


def _publish_after_commit(db: AsyncSession, row: SessionEvent, payload: dict[str, Any]) -> None:
    sync = db.sync_session
    sync.info.setdefault(_PENDING_KEY, []).append((row.session_id, payload, row))
    if not event.contains(sync, "after_commit", _publish_committed):
        event.listen(sync, "after_commit", _publish_committed)
        event.listen(sync, "after_rollback", _drop_pending)


def _publish_committed(session: Any) -> None:
    from .jobs_channel import EVENT_TYPE

    if session.in_nested_transaction():
        return  # a savepoint released: its outer transaction is not committed yet
    pending = session.info.pop(_PENDING_KEY, [])
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:  # a sync caller: the chat reads the stored event when it reconnects
        return
    for session_id, payload, row in pending:
        if row not in session:
            continue  # its savepoint was rolled back
        task = loop.create_task(session_stream_manager.publish(session_id, EVENT_TYPE, payload))
        _publishing.add(task)
        task.add_done_callback(_publishing.discard)


def _drop_pending(session: Any) -> None:
    if not session.in_nested_transaction():  # a savepoint's rollback keeps what the outer transaction offered
        session.info.pop(_PENDING_KEY, None)


__all__ = ["EVENT_TURN_OFFERED", "OFFER_STREAM", "parse_cursor", "record_turn_offer", "replay_turn_offers"]
