"""MCP tools ``work_item_claim``, ``work_item_release`` and ``who_is_working_on``."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException
from mcp.server.fastmcp import Context

from ..db import async_session_factory
from .agent_board.claim_actions import CLAIM_TOOL, RELEASE_TOOL, WHO_TOOL, work_claim_tool_handlers
from .agent_board.identity import request_headers
from .mcp_auto_session import mcp_client_name
from .mcp_knowledge_descriptions import MCP_DESCRIPTIONS
from .mcp_work_access import WORK_MCP_SCOPE, run_secure_work_tool


def register_work_claim_tools(server: Any, authenticated_context: Any) -> None:
    async def call(ctx: Context | None, tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        user_id, _bound, grant_id, scopes = authenticated_context(ctx)
        if WORK_MCP_SCOPE not in scopes:
            raise HTTPException(status_code=403, detail=f"OAuth grant lacks required scope: {WORK_MCP_SCOPE}")
        async with async_session_factory() as db:
            return await run_secure_work_tool(
                db,
                handlers=work_claim_tool_handlers(request_headers(ctx)),
                user_id=user_id,
                grant_id=grant_id,
                client_name=mcp_client_name(ctx),
                tool_name=tool_name,
                arguments=arguments,
            )

    @server.tool(name=CLAIM_TOOL, description=MCP_DESCRIPTIONS[CLAIM_TOOL])
    async def work_item_claim(
        work_item_id: str, paths: list[str] | None = None, lease_seconds: int | None = None,
        ctx: Context | None = None,
    ) -> dict[str, Any]:
        return await call(ctx, CLAIM_TOOL,
                          {"work_item_id": work_item_id, "paths": paths, "lease_seconds": lease_seconds})

    @server.tool(name=RELEASE_TOOL, description=MCP_DESCRIPTIONS[RELEASE_TOOL])
    async def work_item_release(work_item_id: str, ctx: Context | None = None) -> dict[str, Any]:
        return await call(ctx, RELEASE_TOOL, {"work_item_id": work_item_id})

    @server.tool(name=WHO_TOOL, description=MCP_DESCRIPTIONS[WHO_TOOL])
    async def who_is_working_on_tool(
        query: str = "", paths: list[str] | None = None, ctx: Context | None = None
    ) -> dict[str, Any]:
        return await call(ctx, WHO_TOOL, {"query": query, "paths": paths})


__all__ = ["register_work_claim_tools"]
