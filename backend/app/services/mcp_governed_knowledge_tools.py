"""Registers ``knowledge_code_impact``, bound to the connection's session key, on the Knowledge MCP server. No schema
has a ``project_id``: the Workspace comes from the grant or the connection header."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from mcp.server.fastmcp import Context, FastMCP

from ..db import async_session_factory
from .mcp_auto_session import mcp_client_name
from .mcp_governed_caller import SESSION_HEADER, WORKSPACE_HEADER, GovernedMcpToolRunner, McpCaller
from .mcp_knowledge_descriptions import MCP_DESCRIPTIONS

AuthenticatedContext = Callable[[Context | None], tuple[str, list[str] | None, str | None, tuple[str, ...]]]

CLIENT_TOOL_USE_ID_META = "claudecode/toolUseId"


def mcp_caller(ctx: Context | None, authenticate: AuthenticatedContext) -> McpCaller:
    user_id, bound_project_ids, grant_id, scopes = authenticate(ctx)
    request = getattr(ctx.request_context, "request", None) if ctx is not None else None
    headers = getattr(request, "headers", None)
    header = headers.get(WORKSPACE_HEADER) if headers is not None else None
    session_key = headers.get(SESSION_HEADER) if headers is not None else None
    try:
        request_ref = str(ctx.request_id) if ctx is not None else None
    except (AttributeError, ValueError):
        request_ref = None
    tool_use_id = _client_tool_use_id(ctx)
    return McpCaller(
        user_id=user_id,
        grant_id=grant_id,
        scopes=scopes,
        bound_project_ids=tuple(bound_project_ids or ()),
        workspace_header=header,
        client_name=mcp_client_name(ctx),
        request_ref=request_ref,
        session_key=session_key,
        tool_use_id=tool_use_id,
    )


def _client_tool_use_id(ctx: Context | None) -> str | None:
    try:
        meta = ctx.request_context.meta if ctx is not None else None
    except (AttributeError, ValueError):
        return None
    extra = getattr(meta, "model_extra", None) or {}
    value = extra.get(CLIENT_TOOL_USE_ID_META)
    return value if isinstance(value, str) and 0 < len(value) <= 64 and value.isprintable() else None


def register_governed_knowledge_tools(
    server: FastMCP, authenticate: AuthenticatedContext, *, run_tool: GovernedMcpToolRunner
) -> None:
    # ``run_tool`` is the governed chain (scope, rate limit, policy, audit), passed by the server that composes both.
    async def call(ctx: Context | None, tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        caller = mcp_caller(ctx, authenticate)
        # Unset optional arguments stay absent, so the tool applies its own defaults and bounds.
        present = {key: value for key, value in arguments.items() if value is not None}
        async with async_session_factory() as db:
            result = await run_tool(db, caller=caller, tool_name=tool_name, arguments=present)
            await db.commit()
            return result

    @server.tool(description=MCP_DESCRIPTIONS["knowledge_code_impact"])
    async def knowledge_code_impact(
        product: str,
        to_version: str,
        from_version: str | None = None,
        files: list[dict[str, str]] | None = None,
        commit: str | None = None,
        repository: str | None = None,
        ctx: Context | None = None,
    ) -> dict[str, Any]:
        return await call(
            ctx,
            "knowledge_code_impact",
            {
                "product": product,
                "to_version": to_version,
                "from_version": from_version,
                "files": files,
                "commit": commit,
                "repository": repository,
            },
        )


__all__ = ["AuthenticatedContext", "mcp_caller", "register_governed_knowledge_tools"]
