"""How a session's recorded tool call ended (``ToolCall.status``), for its writer and everyone who reads it."""

from __future__ import annotations

TOOL_CALL_STATUS_REQUESTED = "requested"
TOOL_CALL_STATUS_SUCCESS = "success"
TOOL_CALL_STATUS_ERROR = "error"
TOOL_CALL_STATUS_DENIED = "denied_by_policy"

__all__ = ["TOOL_CALL_STATUS_DENIED", "TOOL_CALL_STATUS_ERROR", "TOOL_CALL_STATUS_REQUESTED",
           "TOOL_CALL_STATUS_SUCCESS"]
