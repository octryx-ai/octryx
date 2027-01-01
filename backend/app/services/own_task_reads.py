"""A person's own scheduled tasks and their recent runs, inside the Workspaces the caller is bound to."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import Task, TaskRun, User
from .run_capability.schedule_capability import schedule_declared_capability
from .workspace_access.bound_scope import bound_member_project_ids

WORKSPACE_REFUSED = "Grant is not allowed to access this project"


async def own_task_list(
    db: AsyncSession, *, user: User, bound_project_ids: list[str] | None, arguments: dict[str, Any]
) -> dict[str, Any]:
    accessible = await bound_member_project_ids(db, user.id, bound_project_ids)
    query = select(Task).where(Task.owner_id == user.id)
    requested_project = str(arguments.get("project_id") or "").strip()
    if requested_project:
        if requested_project not in accessible:
            raise HTTPException(status_code=403, detail=WORKSPACE_REFUSED)
        query = query.where(Task.project_id == requested_project)
    rows = (await db.execute(query.order_by(Task.created_at.desc()).limit(50))).scalars().all()
    items = [
        {
            "id": row.id,
            "project_id": row.project_id,
            "name": row.name,
            "description": row.description or "",
            "task_type": row.task_type,
            # No modes on this surface: a task's capability is the class its config declares.
            "capability_class": schedule_declared_capability(row).capability_class,
            "schedule": row.schedule,
            "is_active": bool(row.is_active),
        }
        for row in rows
        if not row.project_id or row.project_id in accessible
    ]
    return {"items": items, "count": len(items)}


async def own_task_runs(
    db: AsyncSession, *, user: User, bound_project_ids: list[str] | None, arguments: dict[str, Any]
) -> dict[str, Any]:
    task_id = str(arguments.get("task_id") or "").strip()
    if not task_id:
        raise HTTPException(status_code=400, detail="task_id is required")
    task = await db.get(Task, task_id)
    if task is None or task.owner_id != user.id:
        raise HTTPException(status_code=404, detail="Task not found")
    accessible = await bound_member_project_ids(db, user.id, bound_project_ids)
    if task.project_id and task.project_id not in accessible:
        raise HTTPException(status_code=403, detail=WORKSPACE_REFUSED)
    query = select(TaskRun).where(TaskRun.task_id == task_id).order_by(TaskRun.started_at.desc()).limit(20)
    rows = (await db.execute(query)).scalars().all()
    items = [
        {
            "id": row.id,
            "status": row.status,
            "session_id": row.session_id,
            "error": row.error,
            "started_at": row.started_at.isoformat() if row.started_at else None,
            "completed_at": row.completed_at.isoformat() if row.completed_at else None,
        }
        for row in rows
    ]
    return {"task_id": task_id, "items": items, "count": len(items)}


__all__ = ["own_task_list", "own_task_runs"]
