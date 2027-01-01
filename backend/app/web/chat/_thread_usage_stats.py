"""Usage, cost and activity totals of a thread (a session and its sub-sessions) for the chat stats panel."""

from __future__ import annotations

from typing import Any

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Message, ToolCall, TurnTrace, UsageEvent
from ._trace_usage_stats import load_trace_usage_stats
from ._workflow_roi_stats import build_workflow_roi_stats

__all__ = ["load_thread_usage_stats"]


async def _usage_event_facts(db: AsyncSession, session_ids: list[str]) -> tuple[Any, list[Any], UsageEvent | None]:
    in_thread = UsageEvent.session_id.in_(session_ids)
    totals = (
        func.count(UsageEvent.id),
        func.coalesce(func.sum(UsageEvent.tokens_in), 0),
        func.coalesce(func.sum(UsageEvent.tokens_out), 0),
        func.coalesce(func.sum(UsageEvent.cost), 0),
    )
    usage_row = (await db.execute(select(*totals).where(in_thread))).one()
    model_usage_rows = (
        await db.execute(
            select(UsageEvent.provider, UsageEvent.model, *totals)
            .where(in_thread)
            .group_by(UsageEvent.provider, UsageEvent.model)
            .order_by(totals[3].desc(), totals[0].desc())
        )
    ).all()
    latest_usage = (
        await db.execute(select(UsageEvent).where(in_thread).order_by(UsageEvent.created_at.desc()).limit(1))
    ).scalar_one_or_none()
    return usage_row, model_usage_rows, latest_usage


async def _count_for_sessions(db: AsyncSession, model: Any, session_ids: list[str]) -> int:
    count_query = select(func.count(model.id)).where(model.session_id.in_(session_ids))
    return int((await db.execute(count_query)).scalar_one() or 0)


async def _message_counts(db: AsyncSession, session_ids: list[str]) -> dict[str, int]:
    total, by_user, by_assistant = (
        await db.execute(
            select(
                func.count(Message.id),
                func.coalesce(func.sum(case((Message.role == "user", 1), else_=0)), 0),
                func.coalesce(func.sum(case((Message.role == "assistant", 1), else_=0)), 0),
            ).where(Message.session_id.in_(session_ids))
        )
    ).one()
    return {
        "message_count": int(total or 0),
        "user_message_count": int(by_user or 0),
        "assistant_message_count": int(by_assistant or 0),
    }


def _zero_cost_reason(usage_request_count: int, tool_activity: int) -> str:
    if usage_request_count == 0 and tool_activity:
        return "No LLM usage events were recorded; this thread contains deterministic tool or workflow activity."
    return ""


def _cost_by_model(model_usage_rows: list[Any]) -> list[dict[str, Any]]:
    return [
        {
            "provider": provider or "",
            "model": model or "",
            "request_count": int(request_count or 0),
            "input_tokens": int(tokens_in or 0),
            "output_tokens": int(tokens_out or 0),
            "cost": float(cost or 0),
        }
        for provider, model, request_count, tokens_in, tokens_out, cost in model_usage_rows
    ]


# ``session_ids``: the thread and its sub-threads, at least the thread itself.
async def load_thread_usage_stats(db: AsyncSession, *, session_ids: list[str]) -> dict[str, Any]:
    usage_row, model_usage_rows, latest_usage = await _usage_event_facts(db, session_ids)
    tool_call_count = await _count_for_sessions(db, ToolCall, session_ids)
    turn_trace_count = await _count_for_sessions(db, TurnTrace, session_ids)
    trace_usage = await load_trace_usage_stats(db, session_ids=session_ids)
    usage_request_count = int(usage_row[0] or 0)
    request_count = usage_request_count or trace_usage["request_count"]
    tokens_in = int(usage_row[1] or 0) or trace_usage["input_tokens"]
    tokens_out = int(usage_row[2] or 0) or trace_usage["output_tokens"]
    deterministic_step_count = max(turn_trace_count - request_count, 0)
    if deterministic_step_count == 0 and usage_request_count == 0 and tool_call_count:
        deterministic_step_count = tool_call_count
    stats = {
        "context_tokens": tokens_in + tokens_out,
        "input_tokens": tokens_in,
        "output_tokens": tokens_out,
        "cache_read_input_tokens": trace_usage["cache_read_input_tokens"],
        "cache_write_input_tokens": trace_usage["cache_write_input_tokens"],
        "non_cached_input_tokens": trace_usage["non_cached_input_tokens"],
        "total_cost": float(usage_row[3] or 0),
        "cost_by_model": _cost_by_model(model_usage_rows),
        "request_count": request_count,
        "llm_request_count": request_count,
        "tool_call_count": tool_call_count,
        "turn_trace_count": turn_trace_count,
        "deterministic_step_count": deterministic_step_count,
        "zero_cost_reason": _zero_cost_reason(usage_request_count, tool_call_count or deterministic_step_count),
        **await _message_counts(db, session_ids),
        "last_model": latest_usage.model if latest_usage else "",
        "last_provider": latest_usage.provider if latest_usage else "",
    }
    stats["workflow_roi"] = await build_workflow_roi_stats(db, session_ids=session_ids, current_metrics=stats)
    return stats
