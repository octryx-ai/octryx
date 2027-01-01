"""Daily worker agendas: built once per local day from handover items, monitors and schedules."""

from __future__ import annotations

import uuid
from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import AgentWorker, User, WorkerDailyAgenda, WorkerShift
from .utils import _get_worker, _latest_shift, _local_date, _require_admin, _serialize_agenda


def _handover_items(latest_shift: WorkerShift | None) -> list[dict[str, Any]]:
    if latest_shift is None:
        return []
    items: list[dict[str, Any]] = []
    for entry in latest_shift.open_items or []:
        data = dict(entry)
        items.append(
            {
                "priority": int(data.get("priority") or 1),
                "type": data.get("type") or "handover_open_item",
                "description": data.get("description") or data.get("title") or "Follow up previous shift item",
                "source": "shift_handover",
            }
        )
    return items


def _routine_items(worker: AgentWorker) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = [
        {
            "priority": 2,
            "type": "monitor",
            "description": f"Review monitor '{monitor.name}' ({monitor.monitor_type}).",
            "source": "worker_monitor",
        }
        for monitor in worker.monitors or []
        if monitor.is_active
    ]
    if worker.schedule_type != "always_on":
        items.append(
            {
                "priority": 3,
                "type": "shift_check",
                "description": f"Confirm {worker.schedule_type} shift coverage and handover readiness.",
                "source": "worker_schedule",
            }
        )
    if worker.report_schedule:
        items.append(
            {
                "priority": 4,
                "type": "report",
                "description": f"Prepare scheduled report for '{worker.report_schedule}'.",
                "source": "worker_reporting",
            }
        )
    return items


def _default_item() -> dict[str, Any]:
    return {
        "priority": 2,
        "type": "monitor",
        "description": "Review worker health, unresolved alerts and current task slots.",
        "source": "default",
    }


async def _agenda_for_day(db: AsyncSession, worker: AgentWorker, day: date) -> WorkerDailyAgenda | None:
    return (
        await db.execute(
            select(WorkerDailyAgenda)
            .where(WorkerDailyAgenda.worker_id == worker.id, WorkerDailyAgenda.date == day)
            .limit(1)
        )
    ).scalar_one_or_none()


async def generate_daily_agenda_for_worker(
    db: AsyncSession,
    *,
    worker: AgentWorker,
    target_date: date | None = None,
) -> dict[str, Any]:
    agenda_date = target_date or _local_date(worker)
    existing = await _agenda_for_day(db, worker, agenda_date)
    if existing is not None:
        return _serialize_agenda(existing)

    items = _handover_items(await _latest_shift(db, worker.id)) + _routine_items(worker)
    if not items:
        items.append(_default_item())
    items.sort(key=lambda item: (int(item.get("priority") or 99), str(item.get("description") or "")))
    agenda = WorkerDailyAgenda(
        id=str(uuid.uuid4()),
        worker_id=worker.id,
        date=agenda_date,
        agenda_items=items[:12],
        status="pending",
    )
    db.add(agenda)
    await db.commit()
    return _serialize_agenda(agenda)


async def ensure_todays_agenda(db: AsyncSession, worker: AgentWorker) -> bool:
    today = _local_date(worker)
    if await _agenda_for_day(db, worker, today) is not None:
        return False
    await generate_daily_agenda_for_worker(db, worker=worker, target_date=today)
    return True


async def get_worker_daily_agenda(
    db: AsyncSession,
    *,
    worker_id: str,
    current_user: User,
    day: date | None = None,
) -> dict[str, Any]:
    await _require_admin(db, current_user)
    worker = await _get_worker(db, worker_id)
    return await generate_daily_agenda_for_worker(db, worker=worker, target_date=day)
