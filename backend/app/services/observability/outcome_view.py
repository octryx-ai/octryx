"""Delivery outcomes over a window, summed only from the dated rows ``workflow_runs.outcome`` writes: per Workspace,
per Epic, and per Epic inside a Workspace."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models.runtime.team_facts import OutcomeFactDaily
from ...time_utils import utc_now

DEFAULT_DAYS = 90
MAX_DAYS = 180
MAX_EPICS = 20
COUNTERS = ("merged", "first_pass_merged", "merged_after_rounds_1", "merged_after_rounds_2", "merged_after_rounds_3",
            "merged_after_rounds_4plus", "review_rounds_sum", "lead_seconds_sum", "cost_api_usd_sum",
            "cost_seat_equivalent_usd_sum", "reverted", "checks_first_reports", "checks_first_green")
_SUMS = [func.coalesce(func.sum(getattr(OutcomeFactDaily, name)), 0).label(name) for name in COUNTERS]


def _share(part: Any, whole: Any) -> float | None:
    return round(float(part) / float(whole), 4) if whole else None


def _per(total: Any, merged: int, digits: int = 4) -> float | None:
    return round(float(Decimal(str(total)) / merged), digits) if merged else None


def summarize(sums: dict[str, Any]) -> dict[str, Any]:
    merged = int(sums.get("merged") or 0)
    rounds = {"1": int(sums.get("merged_after_rounds_1") or 0), "2": int(sums.get("merged_after_rounds_2") or 0),
              "3": int(sums.get("merged_after_rounds_3") or 0), "4+": int(sums.get("merged_after_rounds_4plus") or 0)}
    return {
        "merged": merged,
        "first_pass_rate": _share(sums.get("first_pass_merged") or 0, merged),
        "merged_after_rounds": rounds,
        "merged_unreviewed": max(0, merged - sum(rounds.values())),
        "review_rounds_avg": _per(sums.get("review_rounds_sum") or 0, merged, 2),
        "lead_hours_avg": _per(Decimal(int(sums.get("lead_seconds_sum") or 0)) / 3600, merged, 1),
        "reverted": int(sums.get("reverted") or 0),
        "revert_rate": _share(sums.get("reverted") or 0, merged),
        # Two numbers on purpose: API dollars paid and seat use at list price are never added.
        "cost_api_usd_per_merged": _per(sums.get("cost_api_usd_sum") or 0, merged),
        "cost_seat_equivalent_usd_per_merged": _per(sums.get("cost_seat_equivalent_usd_sum") or 0, merged),
        "first_checks": int(sums.get("checks_first_reports") or 0),
        "first_time_green_rate": _share(sums.get("checks_first_green") or 0, sums.get("checks_first_reports") or 0),
    }


def _window(days: int) -> int:
    return max(1, min(int(days), MAX_DAYS))


async def outcome_summary(db: AsyncSession, workspace_id: str, *, epic_key: str | None = None,
                          days: int = DEFAULT_DAYS) -> dict[str, Any]:
    days = _window(days)
    query = select(*_SUMS).where(OutcomeFactDaily.project_id == workspace_id,
                                 OutcomeFactDaily.day >= utc_now().date() - timedelta(days=days - 1))
    if epic_key is not None:
        query = query.where(OutcomeFactDaily.epic_key == epic_key)
    row = (await db.execute(query)).mappings().one()
    return {"days": days, **summarize(dict(row))}


async def workspace_outcomes(db: AsyncSession, workspace_id: str, *, days: int = DEFAULT_DAYS) -> dict[str, Any]:
    days = _window(days)
    since = utc_now().date() - timedelta(days=days - 1)
    rows = (await db.execute(
        select(OutcomeFactDaily.epic_key, *_SUMS)
        .where(OutcomeFactDaily.project_id == workspace_id, OutcomeFactDaily.day >= since)
        .group_by(OutcomeFactDaily.epic_key)
    )).mappings().all()
    epics = sorted(({"epic_key": row["epic_key"], **summarize(dict(row))} for row in rows if row["epic_key"]),
                   key=lambda epic: (-epic["merged"], epic["epic_key"]))
    return {**await outcome_summary(db, workspace_id, days=days), "epics": epics[:MAX_EPICS]}


__all__ = ["DEFAULT_DAYS", "MAX_DAYS", "outcome_summary", "summarize", "workspace_outcomes"]
