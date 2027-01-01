"""Token totals from the usage payloads of a thread's turn traces."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import TurnTrace

__all__ = ["load_trace_usage_stats"]

# Total -> the payload keys that report it, in the order they are believed.
_USAGE_KEYS = {
    "input_tokens": ("prompt_tokens", "input_tokens", "inputTokens"),
    "output_tokens": ("completion_tokens", "output_tokens", "outputTokens"),
    "cache_read_input_tokens": ("bedrock_cache_read_input_tokens", "cacheReadInputTokens"),
    "cache_write_input_tokens": ("bedrock_cache_write_input_tokens", "cacheWriteInputTokens"),
    "non_cached_input_tokens": ("bedrock_input_tokens_non_cached", "inputTokens"),
}


async def load_trace_usage_stats(db: AsyncSession, *, session_ids: list[str]) -> dict[str, int]:
    totals = {"request_count": 0, **dict.fromkeys(_USAGE_KEYS, 0)}
    if not session_ids:
        return totals
    usage_rows = (
        await db.execute(select(TurnTrace.usage_json).where(TurnTrace.session_id.in_(session_ids)))
    ).scalars()
    for usage in usage_rows:
        if not isinstance(usage, dict) or not usage:
            continue
        totals["request_count"] += 1
        for total, keys in _USAGE_KEYS.items():
            totals[total] += _usage_int(*(usage.get(key) for key in keys))
    return totals


def _usage_int(*values: Any) -> int:
    for value in values:
        try:
            number = int(value or 0)
        except (TypeError, ValueError):
            continue
        if number:
            return number
    return 0
