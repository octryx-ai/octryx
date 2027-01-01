"""Reading a scheduled Task as a flow: whether it is one, and the workflow it starts."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import Task
from ..models.project.task import WORKFLOW_RUN_BINDING


def is_flow(task: Any) -> bool:
    config = getattr(task, "config", None)
    return isinstance(config, dict) and isinstance(config.get("flow"), dict) and bool(config["flow"])


def flow_key(task: Task) -> str:
    workflow = dict(task.config or {}).get("workflow_run") if isinstance(task.config, dict) else None
    return str(dict(workflow or {}).get("workflow_key") or "") if isinstance(workflow, dict) else ""


async def flow_of_workflow(db: AsyncSession, workflow_key: str, project_id: str | None) -> Task | None:
    tasks = (await db.execute(select(Task).where(Task.project_id == project_id,
                                                 Task.dispatch_binding == WORKFLOW_RUN_BINDING))).scalars()
    return next((task for task in tasks if is_flow(task) and flow_key(task) == workflow_key), None)


async def is_flow_workflow(db: AsyncSession, workflow_key: str, project_id: str | None) -> bool:
    return await flow_of_workflow(db, workflow_key, project_id) is not None


__all__ = ["flow_key", "flow_of_workflow", "is_flow", "is_flow_workflow"]
