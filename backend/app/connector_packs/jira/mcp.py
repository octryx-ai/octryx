from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import Context, FastMCP

from app.services.mcp_knowledge_descriptions import MCP_DESCRIPTIONS
from app.services.mcp_tool_call import Call


def register(server: FastMCP, call: Call) -> None:
    _register_search_jira_tickets(server, call)
    _register_get_jira_ticket(server, call)


def _register_search_jira_tickets(server: FastMCP, call: Call) -> None:
    @server.tool(description=MCP_DESCRIPTIONS["search_jira_tickets"])
    async def search_jira_tickets(
        query: str | None = None,
        jql: str | None = None,
        project_key: str | None = None,
        fix_version: str | None = None,
        fix_versions: list[str] | None = None,
        limit: int | None = None,
        start_at: int | None = None,
        connection: str | None = None,
        ctx: Context | None = None,
    ) -> dict[str, Any]:
        return await call(
            ctx,
            "search_jira_tickets",
            {
                "connection": connection,
                "query": query,
                "jql": jql,
                "project_key": project_key,
                "fix_version": fix_version,
                "fix_versions": fix_versions,
                "limit": limit,
                "start_at": start_at,
            },
        )


def _register_get_jira_ticket(server: FastMCP, call: Call) -> None:
    @server.tool(description=MCP_DESCRIPTIONS["get_jira_ticket"])
    async def get_jira_ticket(
        ticket_id: str,
        connection: str | None = None,
        ctx: Context | None = None,
    ) -> dict[str, Any]:
        return await call(ctx, "get_jira_ticket", {"connection": connection, "ticket_id": ticket_id})
