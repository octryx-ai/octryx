"""Incremental work item syncs, one run at a time per configuration."""

from __future__ import annotations

import math
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import WorkItemSyncConfig, WorkItemSyncRun
from ...time_utils import utc_now
from .tracker_read import caller_has_changes

OVERLAP_MINUTES = 5
FULL_RESYNC_HOURS = 24
RUN_LEASE = timedelta(minutes=30)
MODE_FULL = "full"
MODE_INCREMENTAL = "incremental"
SKIPPED_RUN_IN_PROGRESS = "run_in_progress"
OK_STATUSES = ("completed",)


async def acquire_sync_lease(db: AsyncSession, config_id: str, *, now: datetime | None = None) -> bool:
    # ``False`` while another run holds the lease. Committed at once, unless that would commit the caller's changes too:
    # then the lease row stays locked in the caller's transaction, and a second run waits for it.
    now = now or utc_now()
    caller_owns = await caller_has_changes(db)
    # An atomic conditional update: one run per configuration; a crashed run's lease expires after RUN_LEASE
    result = await db.execute(update(WorkItemSyncConfig).where(
        WorkItemSyncConfig.id == config_id,
        or_(WorkItemSyncConfig.run_lease_until.is_(None), WorkItemSyncConfig.run_lease_until < now),
    ).values(run_lease_until=now + RUN_LEASE).execution_options(synchronize_session=False))
    if not caller_owns:
        await db.commit()
    return result.rowcount == 1


async def release_sync_lease(db: AsyncSession, config_id: str, *, skip_locked: bool = False) -> bool:
    # skip_locked: a row another transaction holds stays leased (the lease expires) instead of waiting for it.
    row = select(WorkItemSyncConfig.id).where(WorkItemSyncConfig.id == config_id)
    await db.execute(update(WorkItemSyncConfig).where(WorkItemSyncConfig.id.in_(
        row.with_for_update(skip_locked=True) if skip_locked else row,
    )).values(run_lease_until=None).execution_options(synchronize_session=False))
    return True


async def _last_ok(db: AsyncSession, config_id: str, *, full: bool) -> WorkItemSyncRun | None:
    rows = (await db.execute(select(WorkItemSyncRun).where(
        WorkItemSyncRun.sync_config_id == config_id, WorkItemSyncRun.status.in_(OK_STATUSES),
        WorkItemSyncRun.mode != "dry_run",
    ).order_by(WorkItemSyncRun.started_at.desc()).limit(200))).scalars().all()
    for row in rows:
        if not full or dict(row.summary_json or {}).get("window") != MODE_INCREMENTAL:
            return row
    return None


async def sync_window(db: AsyncSession, config: WorkItemSyncConfig, payload: dict[str, Any], *,
                      now: datetime | None = None) -> dict[str, Any]:
    now = now or utc_now()
    if payload.get("full_resync") is True:
        return {"mode": MODE_FULL, "reason": "requested"}
    last = await _last_ok(db, config.id, full=False)
    if last is None:
        return {"mode": MODE_FULL, "reason": "first_run"}
    hours = dict(config.sync_options_json or {}).get("full_resync_hours", FULL_RESYNC_HOURS)
    hours = hours if type(hours) is int and hours >= 0 else FULL_RESYNC_HOURS
    if hours:
        full = await _last_ok(db, config.id, full=True)
        if full is None or now - full.started_at >= timedelta(hours=hours):
            return {"mode": MODE_FULL, "reason": "scheduled_full_resync"}
    minutes = max(1, math.ceil((now - last.started_at).total_seconds() / 60)) + OVERLAP_MINUTES
    return {"mode": MODE_INCREMENTAL, "minutes": minutes, "since_run": last.id}


__all__ = ["MODE_FULL", "MODE_INCREMENTAL", "OVERLAP_MINUTES", "RUN_LEASE", "SKIPPED_RUN_IN_PROGRESS",
           "acquire_sync_lease", "release_sync_lease", "sync_window"]
