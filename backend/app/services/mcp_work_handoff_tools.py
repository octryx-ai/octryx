"""MCP tools for structured handoffs and takeover requests."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException
from mcp.server.fastmcp import Context

from ..db import async_session_factory
from .agent_board.handoff_actions import READ_TOOL, STATUS_TOOL, TAKEOVER_TOOL, WRITE_TOOL, handoff_tool_handlers
from .agent_board.identity import request_headers
from .mcp_auto_session import mcp_client_name
from .mcp_knowledge_descriptions import MCP_DESCRIPTIONS
from .mcp_work_access import WORK_MCP_SCOPE, run_secure_work_tool


def register_work_handoff_tools(server: Any, authenticated_context: Any) -> None:
    async def call(ctx: Context | None, tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        user_id, _bound, grant_id, scopes = authenticated_context(ctx)
        if WORK_MCP_SCOPE not in scopes:
            raise HTTPException(status_code=403, detail=f"OAuth grant lacks required scope: {WORK_MCP_SCOPE}")
        async with async_session_factory() as db:
            return await run_secure_work_tool(
                db, handlers=handoff_tool_handlers(request_headers(ctx)), user_id=user_id, grant_id=grant_id,
                client_name=mcp_client_name(ctx), tool_name=tool_name, arguments=arguments,
            )

    @server.tool(name=WRITE_TOOL, description=MCP_DESCRIPTIONS[WRITE_TOOL])
    async def work_item_handoff_write(
        work_item_id: str, sections: dict[str, Any], claim_epoch: int | None = None, ctx: Context | None = None
    ) -> dict[str, Any]:
        return await call(ctx, WRITE_TOOL,
                          {"work_item_id": work_item_id, "sections": sections, "claim_epoch": claim_epoch})

    @server.tool(name=READ_TOOL, description=MCP_DESCRIPTIONS[READ_TOOL])
    async def work_item_handoff_read(
        work_item_id: str, version: int | None = None, ctx: Context | None = None
    ) -> dict[str, Any]:
        return await call(ctx, READ_TOOL, {"work_item_id": work_item_id, "version": version})

    @server.tool(name=TAKEOVER_TOOL, description=MCP_DESCRIPTIONS[TAKEOVER_TOOL])
    async def work_item_takeover_request(
        work_item_id: str, reason: str | None = None, ctx: Context | None = None
    ) -> dict[str, Any]:
        return await call(ctx, TAKEOVER_TOOL, {"work_item_id": work_item_id, "reason": reason})

    @server.tool(name=STATUS_TOOL, description=MCP_DESCRIPTIONS[STATUS_TOOL])
    async def work_item_takeover_status(takeover_id: str, ctx: Context | None = None) -> dict[str, Any]:
        return await call(ctx, STATUS_TOOL, {"takeover_id": takeover_id})


__all__ = ["register_work_handoff_tools"]
