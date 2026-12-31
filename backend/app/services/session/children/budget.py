"""A child session's budget: the model gateway refuses its calls once its turns have spent the task's ``budget_usd``."""

from __future__ import annotations

from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ....models import DeviceJob, Session, UsageEvent
from ...session_contracts.child_tasks import child_task

REASON_CHILD_BUDGET_EXHAUSTED = "child_budget_exhausted"


async def child_spend(db: AsyncSession, child: Session) -> Decimal:
    from ...devices.run_trace import GATEWAY_JOB_KEY

    jobs = select(DeviceJob.id).where(DeviceJob.session_id == child.id)
    # The owner's events since the child started (indexed) narrow the JSON match to a few rows.
    total = (await db.execute(
        select(func.coalesce(func.sum(UsageEvent.cost), 0))
        .join(Session, Session.id == UsageEvent.session_id)
        .where(UsageEvent.user_id == child.user_id, UsageEvent.created_at >= child.started_at,
               Session.metadata_[GATEWAY_JOB_KEY].as_string().in_(jobs))
    )).scalar_one()
    return Decimal(str(total or 0))


async def child_budget_exhausted(db: AsyncSession, gateway_session_id: str) -> str | None:
    from ...devices.run_trace import GATEWAY_JOB_KEY

    gateway = await db.get(Session, gateway_session_id) if gateway_session_id else None
    job_id = str((gateway.metadata_ or {}).get(GATEWAY_JOB_KEY) or "") if gateway is not None else ""
    job = await db.get(DeviceJob, job_id) if job_id else None
    child = await db.get(Session, job.session_id) if job is not None else None
    budget = (child_task(child) or {}).get("budget_usd")
    if not budget:
        return None
    spent = await child_spend(db, child)
    # The call that crosses the budget is still served: its cost is known only after the model answers.
    if spent < Decimal(str(budget)):
        return None
    return f"This child session's budget of {budget} USD is used up ({spent:.2f} USD spent)."


__all__ = ["REASON_CHILD_BUDGET_EXHAUSTED", "child_budget_exhausted", "child_spend"]
