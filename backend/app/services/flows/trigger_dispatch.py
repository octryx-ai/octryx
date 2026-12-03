"""Draining the trigger outbox after each commit that wrote events: a portable lease per event, its deliveries, the due
quiet-window batches and pruning; the periodic pass only picks up what a crash left, never looks for changes."""

from __future__ import annotations

import asyncio
import logging
import os
import uuid
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import delete, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ...models import Task, TaskRun, TriggerDelivery, TriggerEvent
from ...time_utils import utc_now

# Imported for their registrations: Octryx's own, webhook and watcher events, wherever flows are dispatched.
from . import trigger_octryx, trigger_watchers, trigger_webhooks  # noqa: F401
from .trigger_delivery import (
    MAX_EVENTS_PER_START,
    REFUSED,
    STARTED,
    STARTING,
    WAITING,
    audit,
    deliver_event,
    refusal,
    start_flow,
)
from .trigger_match import matches, when_of
from .trigger_outbox import on_commit
from .trigger_watch import watch_due_sources
from .trigger_webhook_flow import note_webhook_delivery

logger = logging.getLogger(__name__)
LEASE_SECONDS = 120
CLAIM_BATCH = 100
RETENTION_DAYS = 30
Subscriber = Callable[[AsyncSession, TriggerEvent], Awaitable[None]]
_SUBSCRIBERS: list[Subscriber] = []


def subscribe(subscriber: Subscriber) -> None:
    if subscriber not in _SUBSCRIBERS:
        _SUBSCRIBERS.append(subscriber)


def unsubscribe(subscriber: Subscriber) -> None:
    if subscriber in _SUBSCRIBERS:
        _SUBSCRIBERS.remove(subscriber)


async def _mark_dispatched(db: AsyncSession, event: TriggerEvent) -> bool:
    # Only the pass that marks the event tells its subscribers, in the same transaction: each event counts once,
    # also when a lease ran out and a second pass delivered it too.
    marked = await db.execute(update(TriggerEvent).where(
        TriggerEvent.id == event.id, TriggerEvent.dispatched_at.is_(None)).values(dispatched_at=utc_now()))
    return marked.rowcount == 1


async def _notify(db: AsyncSession, event: TriggerEvent) -> None:
    for subscriber in list(_SUBSCRIBERS):
        try:
            async with db.begin_nested():
                await subscriber(db, event)
        except Exception:  # a subscriber's failure never keeps the event undispatched or the flows waiting
            logger.exception("trigger event subscriber failed event=%s", event.id)


def _scheduler(scheduler: Any | None) -> Any:
    if scheduler is not None:
        return scheduler
    from ...runtime_lifecycle import get_task_scheduler

    return get_task_scheduler()


async def _claim_event(db: AsyncSession, event_id: str, worker: str) -> bool:
    now = utc_now()
    claimed = await db.execute(update(TriggerEvent).where(
        TriggerEvent.id == event_id, TriggerEvent.dispatched_at.is_(None),
        or_(TriggerEvent.claimed_until.is_(None), TriggerEvent.claimed_until < now),
    ).values(claimed_by=worker, claimed_until=now + timedelta(seconds=LEASE_SECONDS)))
    await db.commit()
    return claimed.rowcount == 1


async def _claim_due(db: AsyncSession, ids: list[str]) -> list[TriggerDelivery]:
    # Moving waiting deliveries to starting is the claim: another dispatcher process finds them no longer waiting.
    table = TriggerDelivery.__table__
    claimed = set((await db.execute(update(table).where(table.c.id.in_(ids), table.c.state == WAITING).values(
        state=STARTING, updated_at=utc_now()).returning(table.c.id))).scalars())
    await db.commit()
    return [delivery for delivery_id in ids if delivery_id in claimed
            and (delivery := await db.get(TriggerDelivery, delivery_id, populate_existing=True))]


async def _recheck(db: AsyncSession, task: Task | None, event: TriggerEvent | None) -> tuple[str, str] | None:
    # Each change in the window is checked again on its own: the flow, its When and its limits may have changed.
    if task is None or event is None:
        return REFUSED, "the flow was removed"
    if not any(matches(binding, event) for binding in when_of(task)):
        return REFUSED, "the flow no longer starts on this change"
    return await refusal(db, task, event, deciding=False)


async def _start_due(db: AsyncSession, task_id: str, waiting: list[tuple[str, datetime]], scheduler: Any) -> None:
    task = await db.get(Task, task_id)
    quiet = max([int(item.get("quiet_minutes") or 0) for item in when_of(task)] or [0]) if task else 0
    if task is not None and waiting[0][1] + timedelta(minutes=quiet) > utc_now():
        return
    # One start takes at most MAX_EVENTS_PER_START changes; the rest wait for the next pass.
    chunk = await _claim_due(db, [delivery_id for delivery_id, _created in waiting[:MAX_EVENTS_PER_START]])
    events = {delivery.id: await db.get(TriggerEvent, delivery.event_id) for delivery in chunk}
    outcomes = {delivery.id: await _recheck(db, task, events[delivery.id]) for delivery in chunk}
    starting = [events[delivery.id] for delivery in chunk if outcomes[delivery.id] is None]
    run_id, problem = await start_flow(db, task, starting, scheduler) if starting else ("", "")
    for delivery in chunk:
        state, reason = outcomes[delivery.id] or ((STARTED, None) if run_id else (REFUSED, problem))
        delivery.state, delivery.reason, delivery.task_run_id = state, reason, run_id if state == STARTED else None
        if task is not None:
            audit(db, task, delivery, events[delivery.id].type if events[delivery.id] else "")
            if events[delivery.id] is not None:
                await note_webhook_delivery(db, events[delivery.id], task, delivery)
    await db.commit()


async def _due_batches(db: AsyncSession, scheduler: Any) -> None:
    waiting = (await db.execute(select(TriggerDelivery.id, TriggerDelivery.task_id, TriggerDelivery.created_at).where(
        TriggerDelivery.state == WAITING).order_by(TriggerDelivery.created_at))).all()
    by_task: dict[str, list[tuple[str, datetime]]] = {}
    for delivery_id, task_id, created in waiting:
        by_task.setdefault(task_id, []).append((delivery_id, created))
    for task_id, deliveries in by_task.items():
        try:
            await _start_due(db, task_id, deliveries, scheduler)
        except Exception:  # one flow's failed start never keeps the other flows' starts or the pass's cleanup waiting
            await db.rollback()
            logger.exception("quiet-window start failed flow=%s", task_id)


async def _interrupted(db: AsyncSession) -> None:
    # A start a crashed pass left half done: started if its run was queued before the crash, otherwise said as such.
    stuck = (await db.execute(select(TriggerDelivery).where(
        TriggerDelivery.state == STARTING,
        TriggerDelivery.updated_at < utc_now() - timedelta(seconds=LEASE_SECONDS)))).scalars().all()
    for delivery in stuck:
        queued = await db.scalar(select(TaskRun.id).where(
            TaskRun.task_id == delivery.task_id, TaskRun.trigger_type == "event",
            TaskRun.trigger_id == delivery.event_id).limit(1))
        delivery.state, delivery.reason, delivery.task_run_id = (STARTED, None, queued) if queued else (
            REFUSED, "the start was interrupted", None)
        task = await db.get(Task, delivery.task_id)
        if task is not None:
            audit(db, task, delivery, "")
    await db.commit()


async def _prune(db: AsyncSession) -> None:
    cutoff = utc_now() - timedelta(days=RETENTION_DAYS)
    old = select(TriggerEvent.id).where(TriggerEvent.dispatched_at < cutoff)
    await db.execute(delete(TriggerDelivery).where(TriggerDelivery.event_id.in_(old),
                                                   TriggerDelivery.state != WAITING))
    await db.execute(delete(TriggerEvent).where(TriggerEvent.dispatched_at < cutoff, ~TriggerEvent.id.in_(
        select(TriggerDelivery.event_id))))
    await db.commit()


async def dispatch_pending(session_factory: async_sessionmaker[AsyncSession], *, worker: str = "",
                           scheduler: Any | None = None) -> int:
    worker = worker or f"{os.getpid()}:{uuid.uuid4().hex[:8]}"
    scheduler = _scheduler(scheduler)
    async with session_factory() as db:
        pending = (await db.execute(select(TriggerEvent.id).where(
            TriggerEvent.dispatched_at.is_(None),
            or_(TriggerEvent.claimed_until.is_(None), TriggerEvent.claimed_until < utc_now()),
        ).order_by(TriggerEvent.created_at).limit(CLAIM_BATCH))).scalars().all()
    delivered = 0
    for event_id in pending:
        async with session_factory() as db:
            if not await _claim_event(db, event_id, worker):
                continue
            event = await db.get(TriggerEvent, event_id)
            delivered += len(await deliver_event(db, event, scheduler))
            if await _mark_dispatched(db, event):
                await _notify(db, event)
            await db.commit()
    async with session_factory() as db:
        await _due_batches(db, scheduler)
        await _interrupted(db)
        await _prune(db)
    return delivered


class TriggerDispatchWorker:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession], *, tick_seconds: int = 60) -> None:
        self._session_factory = session_factory
        self._tick = max(5, int(tick_seconds))
        self._task: asyncio.Task | None = None
        self._stop = asyncio.Event()
        self._wake = asyncio.Event()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._subscribed: Subscriber | None = None

    def wake(self) -> None:
        if self._loop is not None and not self._loop.is_closed():
            self._loop.call_soon_threadsafe(self._wake.set)

    async def start(self) -> None:
        if self._task is None or self._task.done():
            from ..observability.team_trends import record_team_facts

            self._subscribed = record_team_facts
            self._loop = asyncio.get_running_loop()
            self._stop.clear()
            on_commit(self.wake)
            subscribe(self._subscribed)
            self._task = asyncio.create_task(self._run())

    async def stop(self) -> None:
        self._stop.set()
        self._wake.set()
        if self._task is not None:
            await self._task
        self._task = None
        if self._subscribed is not None:
            unsubscribe(self._subscribed)
            self._subscribed = None

    async def _run(self) -> None:
        watched: float | None = None
        while not self._stop.is_set():
            self._wake.clear()
            now = asyncio.get_running_loop().time()
            if watched is None or now - watched >= self._tick:  # by the clock: commit wakes never starve it
                watched = now
                try:
                    await watch_due_sources(self._session_factory)
                except Exception:  # logged; the outbox still drains, the next tick looks again
                    logger.exception("source watch pass failed")
            try:
                await dispatch_pending(self._session_factory)
            except Exception:  # a failed pass is logged; the next commit's wake or the tick tries the outbox again
                logger.exception("trigger dispatch pass failed")
            try:
                await asyncio.wait_for(self._wake.wait(), timeout=self._tick)
            except TimeoutError:
                continue

__all__ = ["LEASE_SECONDS", "RETENTION_DAYS", "TriggerDispatchWorker", "dispatch_pending", "subscribe",
           "unsubscribe"]
