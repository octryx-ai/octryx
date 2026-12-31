"""Import path of ``app.tool_contracts.results`` for the tools package."""

from __future__ import annotations

from ..tool_contracts.results import (
    TOOL_CALL_AWAITING_APPROVAL,
    TOOL_EXECUTION_RESULT_VERSION,
    ToolExecutionError,
    ToolExecutionResult,
    ToolOwnerIdentity,
    annotate_tool_result_payload,
    coerce_tool_result_payload,
    safe_tool_error_message,
    tool_call_status,
    tool_owner_identity,
)

__all__ = [
    "TOOL_CALL_AWAITING_APPROVAL",
    "TOOL_EXECUTION_RESULT_VERSION",
    "ToolExecutionError",
    "ToolExecutionResult",
    "ToolOwnerIdentity",
    "annotate_tool_result_payload",
    "coerce_tool_result_payload",
    "safe_tool_error_message",
    "tool_call_status",
    "tool_owner_identity",
]
