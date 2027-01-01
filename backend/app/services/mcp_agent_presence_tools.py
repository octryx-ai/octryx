"""MCP tool ``agent_presence_list``: the Workspace's governed coding-client sessions."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException
from mcp.server.fastmcp import Context

from ..db import async_session_factory
from .agent_presence.listing import AGENT_PRESENCE_TOOL_HANDLERS, LIST_TOOL
from .mcp_auto_session import mcp_client_name
from .mcp_knowledge_descriptions import MCP_DESCRIPTIONS
from .mcp_work_access import WORK_MCP_SCOPE, run_secure_work_tool


def register_agent_presence_tools(server: Any, authenticated_context: Any) -> None:
    @server.tool(name=LIST_TOOL, description=MCP_DESCRIPTIONS[LIST_TOOL])
    async def agent_presence_list_tool(project_id: str, ctx: Context | None = None) -> dict[str, Any]:
        user_id, _bound, grant_id, scopes = authenticated_context(ctx)
        if WORK_MCP_SCOPE not in scopes:
            raise HTTPException(status_code=403, detail=f"OAuth grant lacks required scope: {WORK_MCP_SCOPE}")
        async with async_session_factory() as db:
            return await run_secure_work_tool(
                db,
                handlers=AGENT_PRESENCE_TOOL_HANDLERS,
                user_id=user_id,
                grant_id=grant_id,
                client_name=mcp_client_name(ctx),
                tool_name=LIST_TOOL,
                arguments={"project_id": project_id},
            )


__all__ = ["register_agent_presence_tools"]
