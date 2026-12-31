"""The run phase's tools on the HTTP tool endpoint: what the phase denies or does not name is refused as on the session
MCP endpoint, read from the same session rights, so neither way decides on its own."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from .mcp_caller_workspace import resolve_mcp_workspace
from .mcp_governed_caller import McpCaller
from .mcp_registry_tools import NOT_OFFERED, session_rights
from .mcp_workflow_run_tools import PHASE_OUTPUT_MCP_HANDLERS

#: The run's own tools the session MCP endpoint registers by hand: on both ways their handlers judge the phase.
HANDLER_JUDGED_TOOLS = frozenset({"workflow_confirm", *PHASE_OUTPUT_MCP_HANDLERS})


async def http_phase_deny_refusal(db: AsyncSession, caller: McpCaller, tool_name: str) -> dict[str, Any] | None:
    if tool_name in HANDLER_JUDGED_TOOLS:
        return None
    workspace = resolve_mcp_workspace(caller)
    if not isinstance(workspace, str):
        return None  # no Workspace, no session: the runner answers with the typed refusal
    rights = await session_rights(db, caller, workspace)
    return None if rights.in_phase(tool_name) else dict(NOT_OFFERED)


__all__ = ["HANDLER_JUDGED_TOOLS", "http_phase_deny_refusal"]
