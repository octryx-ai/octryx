"""Actions as an admin authors them: list, create, change and delete, validated before anything is written."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ....models import Project, Task, TaskRun, TaskStep
from ....models.integration.webhook import Webhook
from ...action_run_contracts.agent_binding import has_enabled_steps
from ...agent_mode.authoring import authored_agent_mode, require_explicit_agent_mode
from ...run_capability.schedule_capability import require_valid_schedule_capability
from ...task_schedule_authoring import require_task_schedule
from ._admin_task_serialization import serialize_task
from ._admin_task_stats import serialize_task_with_stats
from .dispatch_binding import require_dispatch

__all__ = ["create_task", "delete_task", "list_tasks", "update_task"]


async def _required_workspace(db: AsyncSession, payload: dict[str, Any]) -> str:
    # An Action always names its Workspace; no silent first-Workspace fallback.
    project_id = str(payload.get("project_id") or "").strip()
    if not project_id:
        from ...run_admission.denials import workspace_required_detail

        raise HTTPException(status_code=422, detail=workspace_required_detail("Choose the Workspace this Action runs in."))
    if await db.get(Project, project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found")
    return project_id


async def create_task(db: AsyncSession, *, user_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    name = str(payload.get("name") or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="name is required")
    # An explicit choice (the admin form always sends its visible one) must name an active mode.
    agent_type = await authored_agent_mode(db, payload)
    project_id = await _required_workspace(db, payload)

    from ....time_utils import utc_now

    require_valid_schedule_capability(payload.get("config") or {})
    from ...run_admission.action_config import require_action_config

    await require_action_config(db, payload.get("config") or {})  # a workflow run or an agent, never both
    # Validated raw, so a non-string never becomes "no schedule" through truthiness.
    await require_task_schedule(payload.get("schedule"))
    # The binding is required and validated against the full new state before anything is written.
    dispatch_binding = await require_dispatch(
        db, binding=payload.get("dispatch_binding"), task_type=payload.get("task_type", "agent_run"),
        config=payload.get("config") or {}, owner_id=user_id, project_id=project_id, has_enabled_steps=False,
    )
    task = Task(
        id=str(uuid.uuid4()),
        project_id=project_id,
        name=name,
        description=payload.get("description", ""),
        task_type=payload.get("task_type", "agent_run"),
        agent_type=agent_type,
        schedule=payload.get("schedule") or None,
        config=payload.get("config") or {},
        max_concurrent_agents=int(payload.get("max_concurrent_agents") or 3),
        is_active=payload.get("is_active", True),
        owner_id=user_id,
        created_at=utc_now(),
        dispatch_binding=dispatch_binding,
    )
    if "default_runtime_selector" in payload:
        task.default_runtime_selector = payload["default_runtime_selector"] or {}
    db.add(task)
    await db.commit()
    await db.refresh(task)
    return serialize_task(
        task,
        run_count=0,
        running_count=0,
        queued_count=0,
        last_run=None,
        step_count=0,
        dependency_count=0,
        dependent_count=0,
        next_queue_priority=None,
    )


async def list_tasks(db: AsyncSession) -> list[dict[str, Any]]:
    from ...automation_schedule_view import is_work_intake_task, started_by

    result = await db.execute(select(Task).order_by(Task.created_at.desc()))
    tasks = result.scalars().all()
    starts = await started_by(db)
    # What starts each Action, and whether Work → Intake owns it (read-only here).
    return [
        {**await serialize_task_with_stats(db, task), "started_by": starts.get(task.id, []),
         "managed_by_work": is_work_intake_task(task)}
        for task in tasks
    ]


async def update_task(db: AsyncSession, *, task_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    task = (await db.execute(select(Task).where(Task.id == task_id))).scalars().first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    # Validated before any field changes; an update without agent_type keeps the stored value.
    agent_type = await require_explicit_agent_mode(db, payload["agent_type"]) if "agent_type" in payload else None

    allowed = (
        "name",
        "description",
        "task_type",
        "agent_type",
        "schedule",
        "config",
        "is_active",
        "max_concurrent_agents",
    )
    if "config" in payload:
        steps = (await db.execute(select(TaskStep).where(TaskStep.task_id == task_id))).scalars().all()
        require_valid_schedule_capability(payload.get("config") or {}, steps)
        from ...run_admission.action_config import require_action_config

        await require_action_config(db, payload.get("config") or {})
    if "schedule" in payload:
        # An omitted schedule keeps the stored value; None/"" remove it; anything else must schedule.
        await require_task_schedule(payload["schedule"])
    # An omitted binding keeps the stored one. A save that sets the binding or changes what it
    # depends on (type, config) is validated as the effective new state.
    dispatch_binding = payload.get("dispatch_binding", task.dispatch_binding)
    if {"dispatch_binding", "task_type", "config"} & set(payload):
        dispatch_binding = await require_dispatch(
            db, binding=dispatch_binding, task_type=payload.get("task_type", task.task_type),
            config=payload["config"] if "config" in payload else task.config, owner_id=task.owner_id,
            project_id=task.project_id, has_enabled_steps=await has_enabled_steps(db, task.id),
        )
    for field in allowed:
        if field in payload:
            setattr(task, field, payload[field])
    if agent_type is not None:
        task.agent_type = agent_type
    if "default_runtime_selector" in payload:
        task.default_runtime_selector = payload["default_runtime_selector"] or {}
    task.dispatch_binding = dispatch_binding
    await db.commit()
    await db.refresh(task)
    return await serialize_task_with_stats(db, task)


async def delete_task(db: AsyncSession, *, task_id: str) -> dict[str, Any]:
    task = (await db.execute(select(Task).where(Task.id == task_id))).scalars().first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    runs = (await db.execute(select(TaskRun).where(TaskRun.task_id == task_id))).scalars().all()
    for run in runs:
        await db.delete(run)
    # A webhook that started this Action reads "needs setup" (its alerts wait, nothing guesses).
    await db.execute(update(Webhook).where(Webhook.task_id == task_id).values(task_id=None))
    await db.delete(task)
    await db.commit()
    return {"status": "deleted"}
