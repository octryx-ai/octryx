"""The scheduled Jira sync task: runs the configured sync."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ....models import (
    Task,
    User,
)
from ..intake.activation import intake_of_task
from ..work_item_values import optional_int
from .jira_sync import run_jira_work_item_sync
from .jira_sync_schedule import WORK_JIRA_SYNC_TASK_TYPE


async def run_scheduled_jira_work_item_sync(
    db: AsyncSession,
    *,
    task: Task,
    task_run,
) -> dict[str, Any]:
    row = await intake_of_task(db, task)
    config_id = row.id
    owner = await db.get(User, task.owner_id)
    if owner is None:
        raise ValueError("Task owner not found")
    payload: dict[str, Any] = {"trigger": "scheduler"}
    limit = optional_int((task.config or {}).get("limit"))
    if limit is not None:
        payload["limit"] = limit
    result = await run_jira_work_item_sync(
        db,
        config_id=config_id,
        current_user=owner,
        payload=payload,
        dry_run=False,
    )
    summary = result["sync_run"].get("summary") or {}
    task_run.output = {
        "mode": WORK_JIRA_SYNC_TASK_TYPE,
        "sync_config_id": config_id,
        "sync_run_id": result["sync_run"]["id"],
        "summary": summary,
    }
    return task_run.output
