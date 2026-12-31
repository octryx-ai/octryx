"""Removal of expired session workspaces that no session or workflow run still uses."""

from __future__ import annotations

import shutil
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Session
from ...time_utils import utc_now_aware

_BUSY_SESSION_STATUSES = frozenset({"running", "pending_approval", "awaiting_subagents"})


async def _holds_open_run_copy(db: AsyncSession, session_id: str) -> bool:
    from ...models import WorkflowRun, WorkflowRunSession
    from ..workflow_run_contracts.lifecycle import TERMINAL_STATUSES

    row = (await db.execute(
        select(WorkflowRunSession.id)
        .join(WorkflowRun, WorkflowRun.id == WorkflowRunSession.run_id)
        .where(WorkflowRunSession.session_id == session_id, WorkflowRun.status.not_in(tuple(TERMINAL_STATUSES)))
        .limit(1)
    )).first()
    return row is not None


async def session_in_use(db: AsyncSession, session_id: str) -> bool:
    session = await db.get(Session, session_id)
    if session is None:
        return False
    if str(session.status or "").strip().lower() in _BUSY_SESSION_STATUSES:
        return True
    return await _holds_open_run_copy(db, session.id)  # a workflow run's working copy lives here until the run ends


async def remove_expired_workspaces(
    db: AsyncSession, base_dir: Path, *, max_age_hours: int,
) -> tuple[list[str], list[str]]:
    deleted: list[str] = []
    skipped: list[str] = []
    if max_age_hours <= 0 or not base_dir.exists():
        return deleted, skipped
    cutoff = utc_now_aware().timestamp() - (max_age_hours * 3600)
    for entry in sorted(base_dir.iterdir(), key=lambda item: item.name.lower()):
        if not entry.is_dir():
            continue
        try:
            stat_result = entry.stat()
        except OSError:
            continue
        if stat_result.st_mtime >= cutoff:
            continue
        if await session_in_use(db, entry.name):
            skipped.append(entry.name)
            continue
        shutil.rmtree(entry, ignore_errors=True)
        deleted.append(entry.name)
    return deleted, skipped


__all__ = ["remove_expired_workspaces", "session_in_use"]
