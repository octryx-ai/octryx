from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import Context, FastMCP

from app.services.mcp_knowledge_descriptions import MCP_DESCRIPTIONS
from app.services.mcp_tool_call import Call


def register(server: FastMCP, call: Call) -> None:
    _register_get_servicenow_record(server, call)
    _register_list_servicenow_records(server, call)
    _register_list_servicenow_incidents(server, call)
    _register_list_servicenow_changes(server, call)


def _register_get_servicenow_record(server: FastMCP, call: Call) -> None:
    @server.tool(description=MCP_DESCRIPTIONS["get_servicenow_record"])
    async def get_servicenow_record(
        table: str,
        sys_id: str,
        fields: str | list[str] | None = None,
        display_value: str | None = None,
        connection: str | None = None,
        ctx: Context | None = None,
    ) -> dict[str, Any]:
        return await call(
            ctx,
            "get_servicenow_record",
            {
                "connection": connection,
                "table": table,
                "sys_id": sys_id,
                "fields": fields,
                "display_value": display_value,
            },
        )


def _register_list_servicenow_records(server: FastMCP, call: Call) -> None:
    @server.tool(description=MCP_DESCRIPTIONS["list_servicenow_records"])
    async def list_servicenow_records(
        table: str,
        query: str | None = None,
        fields: str | list[str] | None = None,
        limit: int | None = None,
        display_value: str | None = None,
        connection: str | None = None,
        ctx: Context | None = None,
    ) -> dict[str, Any]:
        return await call(
            ctx,
            "list_servicenow_records",
            {
                "connection": connection,
                "table": table,
                "query": query,
                "fields": fields,
                "limit": limit,
                "display_value": display_value,
            },
        )


def _register_list_servicenow_incidents(server: FastMCP, call: Call) -> None:
    @server.tool(description=MCP_DESCRIPTIONS["list_servicenow_incidents"])
    async def list_servicenow_incidents(
        query: str | None = None,
        fields: str | list[str] | None = None,
        limit: int | None = None,
        connection: str | None = None,
        ctx: Context | None = None,
    ) -> dict[str, Any]:
        return await call(
            ctx,
            "list_servicenow_incidents",
            {"connection": connection, "query": query, "fields": fields, "limit": limit},
        )


def _register_list_servicenow_changes(server: FastMCP, call: Call) -> None:
    @server.tool(description=MCP_DESCRIPTIONS["list_servicenow_changes"])
    async def list_servicenow_changes(
        query: str | None = None,
        fields: str | list[str] | None = None,
        limit: int | None = None,
        connection: str | None = None,
        ctx: Context | None = None,
    ) -> dict[str, Any]:
        return await call(
            ctx,
            "list_servicenow_changes",
            {"connection": connection, "query": query, "fields": fields, "limit": limit},
        )
