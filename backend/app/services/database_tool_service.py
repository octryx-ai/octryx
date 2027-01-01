"""Managed database connectors and predefined query tools."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.services.database_tool import health
from app.services.database_tool.common import DATABASE_TOOL_PREFIX
from app.services.database_tool.connection_probe import probe_database_connector
from app.services.database_tool.connector_admin import (
    create_database_connector,
    list_database_connectors,
    update_database_connector,
)
from app.services.database_tool.connector_engine import open_connector_engine
from app.services.database_tool.execution import execute_database_query_tool as execute_database_query_tool_internal
from app.tool_contracts.context import ToolContext


async def test_database_connector(db: AsyncSession, connector_id: str) -> dict[str, Any]:
    return await probe_database_connector(db, connector_id, open_engine=open_connector_engine)


# The background check of every due managed database, for the connector health worker.
async def refresh_due_database_health(db: AsyncSession, *, now: datetime, force: bool = False) -> list[dict[str, Any]]:
    return await health.refresh_due_database_health(db, now=now, force=force, probe=test_database_connector)


async def execute_database_query_tool(tool_name: str, params: dict[str, Any], context: ToolContext) -> dict[str, Any]:
    if not tool_name.startswith(DATABASE_TOOL_PREFIX):
        return {"error": f"Unknown database tool: {tool_name}"}
    db = getattr(context, "db", None)
    if db is None:
        return {"error": "Database-backed tools require an active platform database session"}
    return await execute_database_query_tool_internal(
        db,
        tool_name=tool_name,
        params=params or {},
        context=context,
    )


__all__ = [
    "create_database_connector",
    "execute_database_query_tool",
    "list_database_connectors",
    "refresh_due_database_health",
    "test_database_connector",
    "update_database_connector",
]
