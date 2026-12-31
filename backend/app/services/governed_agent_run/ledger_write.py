"""Commit one usage update independently of the calling operation."""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.runtime.usage_session import ledger_session
from app.finish_write import finish_write


async def commit_to_ledger(db: AsyncSession, write: Callable[[AsyncSession], Awaitable[None]]) -> None:
    async def commit() -> None:
        async with ledger_session(db) as ledger:
            await write(ledger)
            await ledger.commit()

    await finish_write(commit())


__all__ = ["commit_to_ledger"]
