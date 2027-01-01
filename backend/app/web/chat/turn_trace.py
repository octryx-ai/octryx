"""The recorded trace of one turn as the run details show it."""

from ...models import TurnTrace
from ...time_utils import utc_isoformat

__all__ = ["serialize_turn_trace"]


def serialize_turn_trace(trace: TurnTrace | None) -> dict | None:
    if not trace:
        return None
    return {
        "id": trace.id,
        "provider": trace.provider or "",
        "model": trace.model or "",
        "inputMessages": trace.input_messages_json if isinstance(trace.input_messages_json, list) else [],
        "contextSnapshot": trace.context_snapshot_json if isinstance(trace.context_snapshot_json, dict) else {},
        "toolTrace": trace.tool_trace_json if isinstance(trace.tool_trace_json, list) else [],
        "rawOutput": trace.raw_output if isinstance(trace.raw_output, dict) else {"content": trace.raw_output or ""},
        "usage": trace.usage_json if isinstance(trace.usage_json, dict) else {},
        "createdAt": utc_isoformat(trace.created_at),
    }
