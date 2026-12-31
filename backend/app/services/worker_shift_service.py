"""Worker shift service: the public shift and agenda operations and the background agenda worker."""

from __future__ import annotations

import asyncio
import logging

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import selectinload

from ..models import AgentWorker
from .worker_shift.agendas import ensure_todays_agenda, generate_daily_agenda_for_worker, get_worker_daily_agenda
from .worker_shift.shifts import (
    ensure_scheduled_shift,
    handover_worker_shift,
    list_worker_shifts,
    start_worker_shift,
)

logger = logging.getLogger(__name__)


async def process_due_worker_agendas(session_factory: async_sessionmaker[AsyncSession]) -> dict[str, int]:
    counters = {"workers_checked": 0, "agendas_created": 0, "shifts_started": 0}
    async with session_factory() as db:
        workers = (
            (
                await db.execute(
                    select(AgentWorker)
                    .options(
                        selectinload(AgentWorker.monitors),
                        selectinload(AgentWorker.runtime_state),
                        selectinload(AgentWorker.onboarding),
                    )
                    .where(AgentWorker.is_active.is_(True))
                )
            )
            .scalars()
            .all()
        )
        for worker in workers:
            counters["workers_checked"] += 1
            if await ensure_todays_agenda(db, worker):
                counters["agendas_created"] += 1
            if await ensure_scheduled_shift(db, worker):
                counters["shifts_started"] += 1
        await db.commit()
    return counters


class WorkerAgendaWorker:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession], interval_seconds: int = 300):
        self._session_factory = session_factory
        self._interval_seconds = interval_seconds
        self._task: asyncio.Task | None = None

    async def _run(self) -> None:
        while True:
            try:
                await process_due_worker_agendas(self._session_factory)
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("Worker agenda worker iteration failed")
            await asyncio.sleep(self._interval_seconds)

    async def start(self) -> None:
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self._run(), name="worker-agenda-worker")

    async def stop(self) -> None:
        if self._task is None:
            return
        self._task.cancel()
        try:
            await self._task
        except asyncio.CancelledError:
            pass
        self._task = None


__all__ = [
    "WorkerAgendaWorker",
    "generate_daily_agenda_for_worker",
    "get_worker_daily_agenda",
    "handover_worker_shift",
    "list_worker_shifts",
    "process_due_worker_agendas",
    "start_worker_shift",
]
