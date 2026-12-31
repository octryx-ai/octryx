"""The governed chain of an external CLI's Knowledge MCP call: scope, active user, rate limit, connection Workspace and
audit. It holds no tool; ``mcp_governed_dispatch`` and the registry endpoint run theirs through it."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from contextlib import nullcontext
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.tool_contracts.handler_clock import HandlerClock

from ..models import User
from .knowledge.retrieval.stage_timing import measuring
from .mcp_auto_session import prepare_mcp_tool_activity
from .mcp_caller_workspace import failure, resolve_mcp_workspace
from .mcp_governed_caller import SESSION_HEADER, WORKSPACE_HEADER, McpCaller
from .mcp_knowledge_observability import audit_mcp_knowledge_tool_call, enforce_mcp_knowledge_rate_limit

READ_SCOPE = "knowledge:read"
WRITE_SCOPE = "knowledge:write"
MEMORY_MCP_TOOLS = frozenset({"memory_recall", "memory_remember"})
# Reads only: their activity row waits for the handler, while a write's row is stored before it runs.
TIMED_MCP_TOOLS = frozenset({"knowledge_search", "knowledge_read"})


def mcp_handler_clock(tool_name: str) -> HandlerClock | None:
    return HandlerClock() if tool_name in TIMED_MCP_TOOLS else None


def _recorded_arguments(tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    # Memory arguments are named, never copied.
    if tool_name in MEMORY_MCP_TOOLS:
        return {"argument_names": sorted(str(key) for key in arguments)}
    return arguments


McpExecute = Callable[[User, str, str], Awaitable[dict[str, Any]]]


async def run_mcp_tool_chain(
    db: AsyncSession, *, caller: McpCaller, tool_name: str, arguments: dict[str, Any], required_scope: str,
    execute: McpExecute, workspace_optional: bool = False, clock: HandlerClock | None = None,
) -> dict[str, Any]:
    # Shared, so a tool with its own dispatch keeps exactly the same chain.
    if required_scope not in caller.scopes:
        return failure("scope_required")
    user = await db.get(User, caller.user_id)
    if user is None or not user.is_active:
        return failure("user_inactive")
    await enforce_mcp_knowledge_rate_limit(api_key_id=caller.grant_id, user_id=caller.user_id, tool_name=tool_name)
    workspace = resolve_mcp_workspace(caller)
    activity = await prepare_mcp_tool_activity(
        db,
        user=user,
        grant_id=caller.grant_id,
        client_name=caller.client_name,
        tool_name=tool_name,
        arguments=_recorded_arguments(tool_name, arguments),
    )
    session_id = str(activity.session_id)
    if clock is None:
        db.add(activity)
        await db.flush()
    if isinstance(workspace, dict) and workspace_optional:
        workspace = ""  # a person-scoped tool runs on the person's own data without a connection Workspace
    try:
        with measuring() if clock is not None else nullcontext() as retrieval:
            result = workspace if isinstance(workspace, dict) else await execute(user, workspace, session_id)
    finally:
        if clock is not None:  # one insert, in the audit's flush below
            activity.duration_ms = clock.elapsed_ms
            db.add(activity)
    await audit_mcp_knowledge_tool_call(
        db,
        user_id=str(user.id),
        api_key_id=caller.grant_id,
        api_key_project_id=",".join(caller.bound_project_ids) or None,
        tool_name=tool_name,
        arguments={"project_id": workspace if isinstance(workspace, str) else ""},
        result=result,
        # A refusal is a fixed state; only that token is audited, never a message or memory text.
        status_value=str(result.get("state") or "error") if "error" in result else "success",
        transport=caller.transport,
        activity=activity,
        retrieval=retrieval,
    )
    return result


__all__ = [
    "MEMORY_MCP_TOOLS",
    "SESSION_HEADER",
    "WORKSPACE_HEADER",
    "McpCaller",
    "mcp_handler_clock",
    "run_mcp_tool_chain",
]
