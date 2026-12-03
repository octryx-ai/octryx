"""How a flow reads: its schedule, next and last runs, this month's cost, why it is paused, and what the viewer may do
with it. A flow whose stored config is malformed still reads (with what it has), never breaks the page."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Task, User, WorkflowRun
from ...time_utils import utc_now_aware
from .authoring import ADMIN_ROLES, workspace_role
from .budget import budget_of, month_cost
from .dispatch_guard import is_flow

HISTORY = 10
NOT_FOUND = {"code": "flow_not_found", "message": "No such flow."}


def flow_config(task: Task) -> dict[str, Any]:
    return dict(dict(task.config or {}).get("flow") or {}) if isinstance(task.config, dict) else {}


def flow_key(task: Task) -> str:
    workflow = dict(task.config or {}).get("workflow_run") if isinstance(task.config, dict) else None
    return str(dict(workflow or {}).get("workflow_key") or "") if isinstance(workflow, dict) else ""


async def visible_flow(db: AsyncSession, user: User, flow_id: str) -> tuple[Task, str]:
    # An unknown flow and another Workspace's flow answer the same 404 body.
    task = await db.get(Task, str(flow_id or ""))
    if task is None or not is_flow(task):
        raise HTTPException(status_code=404, detail=NOT_FOUND)
    try:
        _project, role = await workspace_role(db, user, task.project_id)
    except HTTPException:
        raise HTTPException(status_code=404, detail=NOT_FOUND) from None
    return task, role


def may_change(task: Task, user: User, role: str) -> bool:
    return task.owner_id == user.id or role in ADMIN_ROLES


def _next_run(expression: str | None) -> str | None:
    from ...scheduler.dispatch.cron_schedule import build_cron_trigger

    if not expression:
        return None
    try:
        fire = build_cron_trigger(expression).get_next_fire_time(None, utc_now_aware())
    except ValueError:
        return None
    return fire.isoformat() if fire is not None else None


async def flow_view(db: AsyncSession, task: Task, *, user: User | None = None, role: str = "") -> dict[str, Any]:
    from ...scheduler.dispatch.cron_schedule import split_zone
    from ..workflow_runs.records import main_session_id
    from .trigger_match import when_of
    from .trigger_subject import loop_threshold
    from .trigger_views import last_trigger

    key, flow = flow_key(task), flow_config(task)
    cron, zone = split_zone(task.schedule) if task.schedule else (None, None)
    runs = (await db.execute(select(WorkflowRun).where(
        WorkflowRun.workflow_key == key, WorkflowRun.project_id == task.project_id).order_by(
        WorkflowRun.created_at.desc()).limit(HISTORY))).scalars().all() if key else []
    changes = user is not None and may_change(task, user, role)
    return {
        "id": task.id, "workspace_id": task.project_id, "name": task.name, "workflow_key": key,
        "template": flow.get("template"), "active": bool(task.is_active), "paused_reason": flow.get("paused_reason"),
        "schedule": {"cron": cron, "timezone": zone} if cron else None,
        "next_run_at": _next_run(task.schedule) if task.is_active else None,
        "budget": budget_of(task), "month_cost_usd": await month_cost(db, key, task.project_id) if key else 0.0,
        "others_may_run": flow.get("others_may_run") is True, "may_change": changes,
        "may_run": changes or flow.get("others_may_run") is True,
        "when": when_of(task), "max_starts_per_hour": flow.get("max_starts_per_hour"),
        "loop_threshold": loop_threshold(task),
        "last_trigger": await last_trigger(db, task, user.id if user is not None else None),
        "runs": [{"id": run.id, "status": run.status, "outcome": run.outcome, "node": run.current_node_id,
                  "session_id": await main_session_id(db, run),
                  "created_at": run.created_at.isoformat() if run.created_at else None} for run in runs],
    }


async def list_flows(db: AsyncSession, *, user: User, workspace_id: str) -> list[dict[str, Any]]:
    project, role = await workspace_role(db, user, workspace_id)
    tasks = (await db.execute(select(Task).where(Task.project_id == project.id).order_by(Task.created_at))).scalars()
    return [await flow_view(db, task, user=user, role=role) for task in tasks if is_flow(task)]


async def read_flow(db: AsyncSession, *, user: User, flow_id: str) -> dict[str, Any]:
    task, role = await visible_flow(db, user, flow_id)
    return await flow_view(db, task, user=user, role=role)


__all__ = ["NOT_FOUND", "flow_config", "flow_key", "flow_view", "list_flows", "may_change", "read_flow",
           "visible_flow"]
