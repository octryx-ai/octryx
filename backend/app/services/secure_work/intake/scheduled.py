"""The scheduler's one entry for every intake sync task."""

from __future__ import annotations

from typing import Any, Protocol

from sqlalchemy.ext.asyncio import AsyncSession

from ....models import Task, User, WorkItemSyncConfig
from .activation import intake_is_active, intake_of_task
from .registry import source_for


class IntakeTaskError(ValueError):
    pass


class AnalyzeAfterSync(Protocol):
    # The automatic analyses (opt-in per Workspace) that follow a sync; the platform runtime supplies them.
    async def __call__(self, db: AsyncSession, *, project_id: str | None, source_type: str,
                       actor: User) -> dict[str, Any]: ...


async def _analyze(db: AsyncSession, *, row: WorkItemSyncConfig, owner: User,
                   analyze: AnalyzeAfterSync | None) -> dict[str, Any]:
    if not await intake_is_active(db, row.id):  # switched off during its run: nothing new starts
        return {"started": 0, "results": []}
    if analyze is None:
        return {"started": 0, "results": [], "error": "auto_analyze_not_configured"}
    return await analyze(db, project_id=row.project_id, source_type=row.source_type, actor=owner)


async def run_scheduled_intake(db: AsyncSession, *, task: Task, task_run: Any,
                               analyze: AnalyzeAfterSync | None) -> dict[str, Any]:
    row = await intake_of_task(db, task)
    source = source_for(row.source_type)
    if source is None:
        raise IntakeTaskError("intake sync task without a known source")
    output = await source.run_scheduled(db, task=task, task_run=task_run)
    if source.analyzes_after_sync:
        return output
    owner = await db.get(User, task.owner_id)
    if owner is not None:
        output = {**output, "auto_analyze": await _analyze(db, row=row, owner=owner, analyze=analyze)}
    if task_run is not None:
        task_run.output = output
    return output


__all__ = ["AnalyzeAfterSync", "IntakeTaskError", "run_scheduled_intake"]
