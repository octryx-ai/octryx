"""The real connection test of one managed database."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from ..connection_test_errors import exception_failure
from ..connection_test_result import connection_success
from .connector_engine import open_connector_engine

DatabaseProbe = Callable[[AsyncSession, str], Awaitable[dict[str, Any]]]
OpenEngine = Callable[[AsyncSession, str], Awaitable[AsyncEngine]]


async def probe_database_connector(
    db: AsyncSession, connector_id: str, *, open_engine: OpenEngine = open_connector_engine
) -> dict[str, Any]:
    engine = await open_engine(db, connector_id)
    try:
        async with engine.connect() as conn:
            result = await asyncio.wait_for(conn.execute(text("SELECT 1 AS ok")), timeout=10)
            row = result.mappings().first() or {}
        if row.get("ok") != 1:
            return {"ok": False, "summary": "Database probe query returned no row."}
        return connection_success("Database connection succeeded.")
    except Exception as exc:
        # Driver errors can carry hosts, DSNs and credentials: only the class name is kept.
        return exception_failure("Database", exc)


__all__ = ["DatabaseProbe", "probe_database_connector"]
