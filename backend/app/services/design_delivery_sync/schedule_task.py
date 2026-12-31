"""Schedule a design trace sync using the task and scheduler operations supplied by the caller."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Task
from ..design_sync_schedule.schedule_definition import SYNC_TASK_FIELDS, sync_task_config, sync_task_steps
from .project_workflow import load_project_workflow

CreateTaskFn = Callable[..., Awaitable[dict[str, Any]]]
SerializeTaskFn = Callable[..., Awaitable[dict[str, Any]]]
CreateSchedulerFn = Callable[..., Awaitable[dict[str, Any]]]
RequireSchedulableCronFn = Callable[[str], Awaitable[None]]


async def create_design_trace_sync_workflow_task(
    db: AsyncSession,
    *,
    project_id: str,
    workflow_id: str,
    user_id: str,
    create_task_func: CreateTaskFn,
    serialize_task_with_stats_func: SerializeTaskFn,
    create_scheduler_func: CreateSchedulerFn,
    require_schedulable_cron_func: RequireSchedulableCronFn,
    payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    workflow = await load_project_workflow(db, project_id=project_id, workflow_id=workflow_id)
    raw_payload = dict(payload or {})
    task_name, task_description, cron_expression = _schedule_fields(raw_payload, workflow)
    # Before anything is committed, with the exact string create_scheduler_func validates again below.
    await require_schedulable_cron_func(cron_expression)
    is_active = bool(raw_payload.get("is_active", True))
    limit_per_repository = _limit_per_repository(raw_payload, workflow)
    task_payload = await create_task_func(
        db,
        user_id=user_id,
        payload={
            "project_id": project_id,
            "name": task_name,
            "description": task_description,
            "config": sync_task_config(workflow_id=workflow_id, source_kind=workflow.get("source_kind")),
            "is_active": is_active,
            **SYNC_TASK_FIELDS,
        },
    )
    task = (await db.execute(select(Task).where(Task.id == task_payload["id"]))).scalar_one()
    db.add_all(
        sync_task_steps(
            task_id=task.id,
            project_id=project_id,
            workflow_id=workflow_id,
            workflow_name=workflow["name"],
            limit_per_repository=limit_per_repository,
        )
    )
    await db.commit()
    await db.refresh(task)

    scheduler = await create_scheduler_func(
        db,
        user_id=user_id,
        payload={
            **_scheduler_labels(raw_payload, workflow, task_description=task_description),
            "cron_expression": cron_expression,
            "task_id": task.id,
            "is_active": is_active,
        },
    )
    return {
        "project_id": project_id,
        "workflow": workflow,
        "task": await serialize_task_with_stats_func(db, task),
        "scheduler": scheduler,
    }


def _scheduler_labels(
    raw_payload: dict[str, Any], workflow: dict[str, Any], *, task_description: str
) -> dict[str, str]:
    default_name = f"{workflow['name']} Schedule"
    return {
        "name": str(raw_payload.get("scheduler_name") or default_name).strip() or default_name,
        "description": str(raw_payload.get("scheduler_description") or task_description).strip(),
    }


def _limit_per_repository(raw_payload: dict[str, Any], workflow: dict[str, Any]) -> int:
    return max(
        1,
        min(int(raw_payload.get("limit_per_repository") or workflow.get("limit_per_repository") or 30), 100),
    )


def _schedule_fields(raw_payload: dict[str, Any], workflow: dict[str, Any]) -> tuple[str, str, str]:
    task_name = str(raw_payload.get("task_name") or f"Trace Sync: {workflow['name']}").strip()
    if not task_name:
        raise ValueError("Task name is required")
    task_description = str(
        raw_payload.get("task_description")
        or workflow.get("description")
        or f"Scheduled trace sync for workflow '{workflow['name']}'."
    ).strip()
    cron_expression = str(raw_payload.get("cron_expression") or "").strip()
    if not cron_expression:
        raise ValueError("cron_expression is required")
    return task_name, task_description, cron_expression
