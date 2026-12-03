"""What a flow's model calls cost this month, and its optional cap (no cap unless an admin sets one): a set cap is
checked before the next Compose call."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Task, UsageEvent, WorkflowRun
from ...time_utils import utc_now
from ..workflow_runs.sources.compose import DISPATCH_OWNER as COMPOSE_OWNER

BUDGET_EXCEEDED = "flow_budget_exceeded"


def month_start(now: datetime | None = None) -> datetime:
    return (now or utc_now()).replace(day=1, hour=0, minute=0, second=0, microsecond=0)


async def month_cost(db: AsyncSession, workflow_key: str, project_id: str | None) -> float:
    run_ids = {row[0] for row in (await db.execute(select(WorkflowRun.id).where(
        WorkflowRun.workflow_key == workflow_key, WorkflowRun.project_id == project_id))).all()}
    if not run_ids:
        return 0.0
    rows = (await db.execute(select(UsageEvent.request_id, func.coalesce(UsageEvent.cost, 0)).where(
        UsageEvent.dispatch_owner == COMPOSE_OWNER, UsageEvent.created_at >= month_start()))).all()
    return round(sum(float(cost or 0) for request_id, cost in rows if _run_of(request_id) in run_ids), 6)


def _run_of(request_id: Any) -> str:
    # Compose's request id is "compose:<run id>:<step>" (``workflow_runs/sources/compose.usage_request_id``).
    parts = str(request_id or "").split(":")
    return parts[1] if len(parts) > 2 else ""


def budget_of(task: Task) -> dict[str, Any]:
    return dict(dict(dict(task.config or {}).get("flow") or {}).get("budget") or {})


async def flow_task(db: AsyncSession, workflow_key: str, project_id: str | None) -> Task | None:
    from .dispatch_guard import is_flow
    from .views import flow_key

    # The oldest flow Task of this workflow: the one ``create_flow`` made with the definition (generic Actions
    # cannot claim a flow, ``run_admission.action_config``).
    tasks = (await db.execute(select(Task).where(Task.project_id == project_id).order_by(Task.created_at,
                                                                                      Task.id))).scalars()
    return next((task for task in tasks if is_flow(task) and flow_key(task) == workflow_key), None)


async def budget_refusal(db: AsyncSession, run: WorkflowRun) -> str | None:
    task = await flow_task(db, run.workflow_key, run.project_id)
    cap = budget_of(task).get("max_cost_per_month_usd") if task is not None else None
    if cap is None:
        return None
    spent = await month_cost(db, run.workflow_key, run.project_id)
    if spent < float(cap):
        return None
    return (f"This flow spent {spent:.2f} USD of its {float(cap):.2f} USD this month; "
            "an admin raises the cap, or it waits for next month.")


__all__ = ["BUDGET_EXCEEDED", "budget_of", "budget_refusal", "flow_task", "month_cost", "month_start"]
