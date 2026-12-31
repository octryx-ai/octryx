"""Per-session usage and quality metrics loaded for the workflow ROI comparison."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import ToolCall, TurnTrace, UsageEvent, WorkflowCheckResult

__all__ = ["SessionUsageMetrics", "load_metrics_by_session_id", "load_quality_summary"]


@dataclass(frozen=True)
class SessionUsageMetrics:
    input_tokens: int = 0
    output_tokens: int = 0
    total_cost: float = 0.0
    llm_request_count: int = 0
    tool_call_count: int = 0
    turn_trace_count: int = 0

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens

    @property
    def deterministic_step_count(self) -> int:
        deterministic_steps = max(self.turn_trace_count - self.llm_request_count, 0)
        if deterministic_steps == 0 and self.llm_request_count == 0 and self.tool_call_count:
            return self.tool_call_count
        return deterministic_steps


async def _count_by_session(db: AsyncSession, model: Any, session_ids: list[str]) -> dict[str, int]:
    rows = (
        await db.execute(
            select(model.session_id, func.count(model.id))
            .where(model.session_id.in_(session_ids))
            .group_by(model.session_id)
        )
    ).all()
    return {str(session_id): int(count or 0) for session_id, count in rows}


async def load_metrics_by_session_id(db: AsyncSession, session_ids: list[str]) -> dict[str, SessionUsageMetrics]:
    if not session_ids:
        return {}
    usage_rows = (
        await db.execute(
            select(
                UsageEvent.session_id,
                func.count(UsageEvent.id),
                func.coalesce(func.sum(UsageEvent.tokens_in), 0),
                func.coalesce(func.sum(UsageEvent.tokens_out), 0),
                func.coalesce(func.sum(UsageEvent.cost), 0),
            )
            .where(UsageEvent.session_id.in_(session_ids))
            .group_by(UsageEvent.session_id)
        )
    ).all()
    usage_by_session_id = {str(row[0]): row[1:] for row in usage_rows}
    tool_calls = await _count_by_session(db, ToolCall, session_ids)
    turn_traces = await _count_by_session(db, TurnTrace, session_ids)
    metrics: dict[str, SessionUsageMetrics] = {}
    for session_id in session_ids:
        requests, tokens_in, tokens_out, cost = usage_by_session_id.get(session_id, (0, 0, 0, 0))
        metrics[session_id] = SessionUsageMetrics(
            input_tokens=int(tokens_in or 0),
            output_tokens=int(tokens_out or 0),
            total_cost=float(cost or 0),
            llm_request_count=int(requests or 0),
            tool_call_count=tool_calls.get(session_id, 0),
            turn_trace_count=turn_traces.get(session_id, 0),
        )
    return metrics


async def load_quality_summary(
    db: AsyncSession,
    *,
    current_session_ids: list[str],
    baseline_session_ids: list[str],
) -> dict[str, Any]:
    # The sessions already share one workflow identity; their check results are the quality signal.
    session_ids = [*current_session_ids, *baseline_session_ids]
    if not session_ids:
        return {"status": "not_measured", "current": {}, "baseline": {}}
    query = select(WorkflowCheckResult).where(WorkflowCheckResult.session_id.in_(session_ids))
    rows = (await db.execute(query)).scalars().all()
    current = _quality_bucket(rows, set(current_session_ids))
    baseline = _quality_bucket(rows, set(baseline_session_ids))
    status = "measured" if current["run_count"] or baseline["run_count"] else "not_measured"
    return {"status": status, "current": current, "baseline": baseline}


def _quality_bucket(rows: list[WorkflowCheckResult], session_ids: set[str]) -> dict[str, Any]:
    matching = [row for row in rows if row.session_id in session_ids]
    passed = sum(1 for row in matching if row.state == "passed")
    return {
        "run_count": len(matching),
        "passed_count": passed,
        "failed_count": len(matching) - passed,
        "pass_rate": (passed / len(matching)) if matching else 0.0,
    }
