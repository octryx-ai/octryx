from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import Context, FastMCP

from app.services.mcp_knowledge_descriptions import MCP_DESCRIPTIONS
from app.services.mcp_tool_call import Call


def register(server: FastMCP, call: Call) -> None:
    _register_search_confluence(server, call)
    _register_get_confluence_page(server, call)
    _register_list_confluence_page_updates(server, call)


def _register_search_confluence(server: FastMCP, call: Call) -> None:
    @server.tool(description=MCP_DESCRIPTIONS["search_confluence"])
    async def search_confluence(
        query: str | None = None,
        cql: str | None = None,
        space_key: str | None = None,
        include_child_summary: bool | None = None,
        child_limit: int | None = None,
        limit: int | None = None,
        connection: str | None = None,
        ctx: Context | None = None,
    ) -> dict[str, Any]:
        return await call(
            ctx,
            "search_confluence",
            {
                "connection": connection,
                "query": query,
                "cql": cql,
                "space_key": space_key,
                "include_child_summary": include_child_summary,
                "child_limit": child_limit,
                "limit": limit,
            },
        )


def _register_get_confluence_page(server: FastMCP, call: Call) -> None:
    @server.tool(description=MCP_DESCRIPTIONS["get_confluence_page"])
    async def get_confluence_page(
        page_id: str | None = None,
        title: str | None = None,
        space_key: str | None = None,
        connection: str | None = None,
        ctx: Context | None = None,
    ) -> dict[str, Any]:
        return await call(
            ctx,
            "get_confluence_page",
            {"connection": connection, "page_id": page_id, "title": title, "space_key": space_key},
        )


def _register_list_confluence_page_updates(server: FastMCP, call: Call) -> None:
    @server.tool(description=MCP_DESCRIPTIONS["list_confluence_page_updates"])
    async def list_confluence_page_updates(
        days: int | None = None, limit: int | None = None, ctx: Context | None = None
    ) -> dict[str, Any]:
        return await call(ctx, "list_confluence_page_updates", {"days": days, "limit": limit})
