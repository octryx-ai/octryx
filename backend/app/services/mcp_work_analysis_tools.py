"""MCP tools ``work_item_analyze`` and ``work_item_analysis_submit``."""

from __future__ import annotations

from functools import partial
from typing import Any

from fastapi import HTTPException
from mcp.server.fastmcp import Context
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import async_session_factory
from ..models import User
from .mcp_auto_session import mcp_client_name
from .mcp_governed_knowledge import SESSION_HEADER
from .mcp_knowledge_descriptions import MCP_DESCRIPTIONS
from .mcp_work_access import WORK_MCP_SCOPE, WorkGrantScope, run_secure_work_tool, scoped_work_item
from .work_item_analysis.runner import MODE_MANUAL, analyze_work_item
from .work_item_analysis.seat_session import SUBMIT_TOOL
from .work_item_analysis.seat_submit import submit_seat_analysis

ANALYZE_TOOL = "work_item_analyze"


async def work_item_analyze(
    db: AsyncSession, *, user: User, scope: WorkGrantScope, arguments: dict[str, Any]
) -> dict[str, Any]:
    item = await scoped_work_item(db, scope, arguments.get("work_item_id"))
    return await analyze_work_item(db, item=item, user=user, mode=MODE_MANUAL)


async def work_item_analysis_submit(
    db: AsyncSession, *, user: User, scope: WorkGrantScope, arguments: dict[str, Any], session_key: str | None
) -> dict[str, Any]:
    return await submit_seat_analysis(db, user=user, scope=scope, session_key=session_key,
                                      analysis=arguments.get("analysis"))


def work_analysis_tool_handlers(session_key: str | None = None) -> dict[str, Any]:
    return {ANALYZE_TOOL: work_item_analyze, SUBMIT_TOOL: partial(work_item_analysis_submit, session_key=session_key)}


def _session_key(ctx: Context | None) -> str | None:
    request = getattr(ctx.request_context, "request", None) if ctx is not None else None
    headers = getattr(request, "headers", None)
    value = headers.get(SESSION_HEADER) if headers is not None else None
    return value.strip()[:64] if isinstance(value, str) and value.strip() else None


def register_work_analysis_tools(server: Any, authenticated_context: Any) -> None:
    @server.tool(name=ANALYZE_TOOL, description=MCP_DESCRIPTIONS[ANALYZE_TOOL])
    async def work_item_analyze_tool(work_item_id: str, ctx: Context | None = None) -> dict[str, Any]:
        user_id, _bound, grant_id, scopes = authenticated_context(ctx)
        if WORK_MCP_SCOPE not in scopes:
            raise HTTPException(status_code=403, detail=f"OAuth grant lacks required scope: {WORK_MCP_SCOPE}")
        async with async_session_factory() as db:
            return await run_secure_work_tool(
                db,
                handlers=work_analysis_tool_handlers(),
                user_id=user_id,
                grant_id=grant_id,
                client_name=mcp_client_name(ctx),
                tool_name=ANALYZE_TOOL,
                arguments={"work_item_id": work_item_id},
            )

    @server.tool(name=SUBMIT_TOOL, description=MCP_DESCRIPTIONS[SUBMIT_TOOL])
    async def work_item_analysis_submit_tool(analysis: dict[str, Any], ctx: Context | None = None) -> dict[str, Any]:
        user_id, _bound, grant_id, scopes = authenticated_context(ctx)
        if WORK_MCP_SCOPE not in scopes:
            raise HTTPException(status_code=403, detail=f"OAuth grant lacks required scope: {WORK_MCP_SCOPE}")
        async with async_session_factory() as db:
            return await run_secure_work_tool(
                db,
                handlers=work_analysis_tool_handlers(_session_key(ctx)),
                user_id=user_id,
                grant_id=grant_id,
                client_name=mcp_client_name(ctx),
                tool_name=SUBMIT_TOOL,
                arguments={"analysis": analysis},
            )


__all__ = [
    "ANALYZE_TOOL",
    "register_work_analysis_tools",
    "work_analysis_tool_handlers",
    "work_item_analysis_submit",
    "work_item_analyze",
]
