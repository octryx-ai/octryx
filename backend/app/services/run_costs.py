"""What the model calls of a run's sessions cost: the API cost, and apart from it the seat calls' price at list."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import UsageEvent, WorkflowRunSession
from .model_cost.contract import SEAT_COST_SOURCE


@dataclass
class RunCost:
    api_usd: float = 0.0
    seat_api_equivalent_usd: float = 0.0
    seat_unpriced_calls: int = 0

    def as_dict(self) -> dict[str, Any]:
        return {"cost_usd": round(self.api_usd, 6), "seat_api_equivalent_usd": round(self.seat_api_equivalent_usd, 6),
                "seat_unpriced_calls": self.seat_unpriced_calls}


async def run_cost_split(db: AsyncSession, run_ids: list[str]) -> dict[str, RunCost]:
    if not run_ids:
        return {}
    pairs = set((await db.execute(select(WorkflowRunSession.run_id, WorkflowRunSession.session_id)
                                  .where(WorkflowRunSession.run_id.in_(run_ids)))).all())
    sessions = sorted({sid for _, sid in pairs})
    per_session: dict[str, tuple[float, float, int]] = {}
    if sessions:
        seat = UsageEvent.cost_source == SEAT_COST_SOURCE
        rows = (await db.execute(
            select(UsageEvent.session_id, func.sum(UsageEvent.cost),
                   func.sum(case((seat, UsageEvent.list_cost), else_=None)),
                   func.sum(case((seat & UsageEvent.list_cost.is_(None), 1), else_=0)))
            .where(UsageEvent.session_id.in_(sessions)).group_by(UsageEvent.session_id))).all()
        per_session = {sid: (float(cost or 0), float(listed or 0), int(unpriced or 0))
                       for sid, cost, listed, unpriced in rows}
    totals = {run_id: RunCost() for run_id in run_ids}
    for run_id, sid in pairs:
        cost, listed, unpriced = per_session.get(sid, (0.0, 0.0, 0))
        total = totals[run_id]
        total.api_usd += cost
        total.seat_api_equivalent_usd += listed
        total.seat_unpriced_calls += unpriced
    return totals


__all__ = ["RunCost", "run_cost_split"]
