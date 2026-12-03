"""A flow's team trends: the last 30 days against the 30 before, for the team and for each customer whose requests
moved, read from the dated team facts when the block runs. A post names organisations, never a person."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ....models import WorkflowRun
from ...observability.trend_view import MONTH_DAYS, month_comparison
from ..graph import SUCCEEDED, PhasedNode
from ..platform.dispatch import ToolOutcome
from .team_view import escaped_markdown

TRENDS_KEY = "team_trends"
SHORT_KEY = 6
MAX_POSTED_NAME = 120


async def team_trends(db: AsyncSession, run: WorkflowRun, params: dict[str, Any],
                      node: PhasedNode | None) -> tuple[ToolOutcome, str]:
    del params
    view = await month_comparison(db, run.project_id)
    step = node.id if node is not None else TRENDS_KEY
    run.context = {**dict(run.context or {}),
                   TRENDS_KEY: {**dict(dict(run.context or {}).get(TRENDS_KEY) or {}), step: view}}
    return ToolOutcome(SUCCEEDED, {"customers": len(view["customers"])}, ""), SUCCEEDED


def trends_view(run: WorkflowRun) -> dict[str, Any] | None:
    views = list(dict(dict(run.context or {}).get(TRENDS_KEY) or {}).values())
    return dict(views[-1]) if views else None


def subject_name(row: dict[str, Any]) -> str:
    # A post never names a person: a requester shows only by a short pseudonym.
    if row.get("kind") == "customer" and row.get("label"):
        return str(row["label"])
    key = str(row.get("key") or "")
    short = key.split(":", 1)[-1][:SHORT_KEY] if key.startswith("p:") else key
    return f"{'A requester' if row.get('kind') == 'requester' else 'A customer'} ({short})"


def bounded_name(row: dict[str, Any]) -> str:
    # A source's organisation name is outside text: one line and bounded wherever it goes, a post or a model call.
    name = " ".join(subject_name(row).split())
    return name if len(name) <= MAX_POSTED_NAME else f"{name[:MAX_POSTED_NAME - 1]}…"


def _posted_name(row: dict[str, Any]) -> str:
    return escaped_markdown(bounded_name(row))


def change_text(row: dict[str, Any]) -> str:
    now, before = int(row["now"]), int(row["before"])
    if row["change"] == "fall":
        return f"fewer requests than the month before ({now} against {before})"
    if not before:
        return f"{now} requests, none the month before"
    return f"{round(now / before, 1):g}× the requests of the month before ({now} against {before})"


def posted_trends(run: WorkflowRun) -> str:
    view = trends_view(run)
    if not view:
        return ""
    team = view["team"]
    totals = ", ".join(f"{name} {team[name]['now']} ({team[name]['before']})"
                       for name in ("opened", "closed", "blocked"))
    lines = [f"**Team trends**, the last {MONTH_DAYS} days (the {MONTH_DAYS} before in brackets)", f"- Team: {totals}"]
    lines += [f"- {_posted_name(row)}: {change_text(row)}" for row in view.get("customers") or []]
    return "\n".join(lines)


__all__ = ["TRENDS_KEY", "bounded_name", "change_text", "posted_trends", "subject_name", "team_trends", "trends_view"]
