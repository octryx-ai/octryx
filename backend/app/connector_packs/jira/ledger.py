from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import Context, FastMCP

from app.db import async_session_factory
from app.services.mcp_governed_dispatch import run_governed_mcp_tool
from app.services.mcp_governed_knowledge_tools import AuthenticatedContext, mcp_caller
from app.services.mcp_knowledge_descriptions import BUILT_IN_DESCRIPTION_SUFFIXES
from app.tool_definitions.jira_release import get_jira_release_definitions

_RELEASE_STATUS_DESCRIPTION = get_jira_release_definitions()["jira_release_status"]["function"]["description"]


def register(server: FastMCP, authenticate: AuthenticatedContext) -> None:
    @server.tool(description=_RELEASE_STATUS_DESCRIPTION + BUILT_IN_DESCRIPTION_SUFFIXES["jira_release_status"])
    async def jira_release_status(product: str, version: str, ctx: Context | None = None) -> dict[str, Any]:
        caller = mcp_caller(ctx, authenticate)
        arguments = {"product": product, "version": version}
        async with async_session_factory() as db:
            result = await run_governed_mcp_tool(
                db, caller=caller, tool_name="jira_release_status", arguments=arguments
            )
            await db.commit()
            return result
