"""The records of a turn a gate stopped: its trace with the run summary, and the gate's decision under the same run."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ...agent.runtime.trace_runtime import persist_turn_trace
from ..decisions.gates import record_gate_outcome
from ..request_context import get_current_request_id
from ..run_records.summary import in_app_run_key


async def record_held_turn(
    db: AsyncSession, *, session_id: str, message_id: str | None, gate_output: dict[str, Any],
) -> None:
    request_id = get_current_request_id() or ""
    trace = await persist_turn_trace(
        db=db, session_id=session_id, message_id=message_id, provider="execution-gate", model="", input_messages=[],
        context_snapshot={"request_id": request_id}, tool_trace=[], raw_output=gate_output, usage={},
    )
    await record_gate_outcome(db, session_id=session_id, run_key=in_app_run_key(request_id, trace.id),
                              raw_output=gate_output)


__all__ = ["record_held_turn"]
