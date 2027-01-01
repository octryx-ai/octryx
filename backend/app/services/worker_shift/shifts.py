"""Worker shifts: listing, starting and handing over."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import AgentWorker, User, WorkerShift
from ...time_utils import utc_now
from .utils import (
    _active_shift,
    _build_handover_summary,
    _collect_completed_items,
    _collect_open_items,
    _default_shift_type,
    _get_worker,
    _is_within_work_hours,
    _require_admin,
    _serialize_shift,
)


def _new_shift(worker: AgentWorker, shift_type: str) -> WorkerShift:
    return WorkerShift(
        id=str(uuid.uuid4()),
        worker_id=worker.id,
        shift_start=utc_now(),
        shift_type=shift_type,
        status="active",
        open_items=[],
        completed_items=[],
    )


async def list_worker_shifts(
    db: AsyncSession,
    *,
    worker_id: str,
    current_user: User,
    limit: int = 20,
) -> list[dict[str, Any]]:
    await _require_admin(db, current_user)
    await _get_worker(db, worker_id)
    rows = (
        (
            await db.execute(
                select(WorkerShift)
                .where(WorkerShift.worker_id == worker_id)
                .order_by(WorkerShift.shift_start.desc())
                .limit(max(1, min(int(limit), 100)))
            )
        )
        .scalars()
        .all()
    )
    return [_serialize_shift(row) for row in rows]


async def start_worker_shift(
    db: AsyncSession,
    *,
    worker_id: str,
    current_user: User,
    payload: dict[str, Any],
) -> dict[str, Any]:
    await _require_admin(db, current_user)
    worker = await _get_worker(db, worker_id)
    existing = await _active_shift(db, worker_id)
    if existing is not None:
        return _serialize_shift(existing)
    shift = _new_shift(worker, str(payload.get("shift_type") or _default_shift_type(worker)).strip())
    db.add(shift)
    await db.commit()
    return _serialize_shift(shift)


async def ensure_scheduled_shift(db: AsyncSession, worker: AgentWorker) -> bool:
    # The caller commits.
    if not _is_within_work_hours(worker) or await _active_shift(db, worker.id) is not None:
        return False
    db.add(_new_shift(worker, _default_shift_type(worker)))
    return True


async def handover_worker_shift(
    db: AsyncSession,
    *,
    worker_id: str,
    shift_id: str,
    current_user: User,
    payload: dict[str, Any],
) -> dict[str, Any]:
    await _require_admin(db, current_user)
    worker = await _get_worker(db, worker_id)
    shift = await db.get(WorkerShift, shift_id)
    if shift is None or shift.worker_id != worker.id:
        raise HTTPException(status_code=404, detail="Worker shift not found")
    if shift.status != "active":
        return _serialize_shift(shift)
    shift.shift_end = utc_now()
    shift.open_items = await _collect_open_items(db, worker, shift.shift_start)
    shift.completed_items = await _collect_completed_items(db, worker, shift.shift_start or utc_now())
    shift.escalations_count = sum(1 for item in shift.open_items if item.get("type") == "monitor_alert")
    shift.autonomous_actions_count = sum(1 for item in shift.completed_items if item.get("type") == "trust_success")
    shift.handover_summary = (payload.get("handover_summary") or "").strip() or await _build_handover_summary(
        db,
        worker=worker,
        shift=shift,
        open_items=list(shift.open_items or []),
        completed_items=list(shift.completed_items or []),
    )
    requested_status = str(payload.get("status") or "handed_over").strip().lower()
    shift.status = requested_status if requested_status in {"completed", "handed_over"} else "handed_over"
    await db.commit()
    return _serialize_shift(shift)
