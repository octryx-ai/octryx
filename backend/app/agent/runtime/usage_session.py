"""The short session of a governed model call's own reads and writes, apart from its caller's transaction."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine, AsyncSession

from ...db.core import independent_write_engine, sqlite_transaction_connection


async def _ledger_bind(db: AsyncSession) -> AsyncConnection | AsyncEngine:
    if isinstance(db.bind, AsyncConnection):
        return db.bind
    # A second SQLite connection would wait for a lock that its own caller holds: that caller's commit decides.
    return await sqlite_transaction_connection(db) or independent_write_engine(db.bind)


@asynccontextmanager
async def ledger_session(db: AsyncSession) -> AsyncIterator[AsyncSession]:
    bind = await _ledger_bind(db)
    async with AsyncSession(bind, expire_on_commit=False, join_transaction_mode="create_savepoint") as ledger:
        yield ledger


__all__ = ["ledger_session"]
