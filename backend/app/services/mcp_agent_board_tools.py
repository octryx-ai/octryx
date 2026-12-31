"""MCP tools ``board_post``, ``board_read`` and ``board_ack``: the agent message board."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from fastapi import HTTPException
from mcp.server.fastmcp import Context
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import async_session_factory
from .agent_board.identity import request_headers
from .agent_board.tool_handlers import board_tool_handlers
from .mcp_auto_session import mcp_client_name
from .mcp_board_tool_names import ACK_TOOL, POST_TOOL, READ_TOOL
from .mcp_knowledge_descriptions import MCP_DESCRIPTIONS
from .mcp_run_board import run_board_handlers, run_board_scope, run_board_tool
from .mcp_work_access import WORK_MCP_SCOPE, WorkGrantScope, run_secure_work_tool


async def board_call(db: AsyncSession, *, headers: Mapping[str, str], user_id: str, grant_id: str | None,
                     scopes: Any, client_name: str, tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    # Without ``work:manage`` only the caller's own run board.
    handlers = board_tool_handlers(headers)
    resolve_scope = None
    if WORK_MCP_SCOPE not in scopes:
        if not run_board_tool(tool_name, scopes):
            raise HTTPException(status_code=403, detail=f"OAuth grant lacks required scope: {WORK_MCP_SCOPE}")
        resolved: dict[str, Any] = {}

        async def resolve_scope(db: AsyncSession, user: Any) -> WorkGrantScope:
            scope, resolved["run"] = await run_board_scope(db, user=user, grant_id=grant_id, headers=headers)
            return scope

        handlers = run_board_handlers(handlers, lambda: resolved["run"])
    return await run_secure_work_tool(db, handlers=handlers, user_id=user_id, grant_id=grant_id,
                                      client_name=client_name, tool_name=tool_name, arguments=arguments,
                                      resolve_scope=resolve_scope)


def register_agent_board_tools(server: Any, authenticated_context: Any) -> None:
    async def call(ctx: Context | None, tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        user_id, _bound, grant_id, scopes = authenticated_context(ctx)
        async with async_session_factory() as db:
            return await board_call(db, headers=request_headers(ctx), user_id=user_id, grant_id=grant_id,
                                    scopes=scopes, client_name=mcp_client_name(ctx), tool_name=tool_name,
                                    arguments=arguments)

    @server.tool(name=POST_TOOL, description=MCP_DESCRIPTIONS[POST_TOOL])
    async def board_post(
        kind: str,
        body: str,
        work_item_id: str | None = None,
        reply_to: str | None = None,
        to_user_id: str | None = None,
        to_agent_hash: str | None = None,
        to_role: str | None = None,
        options: list[str] | None = None,
        project_id: str | None = None,
        ctx: Context | None = None,
    ) -> dict[str, Any]:
        return await call(ctx, POST_TOOL, {
            "kind": kind, "body": body, "work_item_id": work_item_id, "reply_to": reply_to,
            "to_user_id": to_user_id, "to_agent_hash": to_agent_hash, "to_role": to_role, "options": options,
            "project_id": project_id,
        })

    @server.tool(name=READ_TOOL, description=MCP_DESCRIPTIONS[READ_TOOL])
    async def board_read(
        cursor: str | None = None,
        work_item_id: str | None = None,
        kind: str | None = None,
        addressed_to_me: bool = False,
        limit: int = 50,
        project_id: str | None = None,
        ctx: Context | None = None,
    ) -> dict[str, Any]:
        return await call(ctx, READ_TOOL, {
            "cursor": cursor, "work_item_id": work_item_id, "kind": kind, "addressed_to_me": addressed_to_me,
            "limit": limit, "project_id": project_id,
        })

    @server.tool(name=ACK_TOOL, description=MCP_DESCRIPTIONS[ACK_TOOL])
    async def board_ack(message_ids: list[str], ctx: Context | None = None) -> dict[str, Any]:
        return await call(ctx, ACK_TOOL, {"message_ids": message_ids})


__all__ = ["board_call", "register_agent_board_tools"]
