"""The role catalog for one transaction alone, also against processes of an earlier release."""

# Wait for readers from earlier releases that check a version without taking a row lock.
from __future__ import annotations

import asyncio
import time

from sqlalchemy import Table, func, select
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.schema import ExecutableDDLElement

from ...models.runtime.work_role_model import WorkRole, WorkRoleFunction, WorkRoleFunctionLink

CATALOG_TABLES: tuple[Table, ...] = (WorkRole.__table__, WorkRoleFunction.__table__, WorkRoleFunctionLink.__table__)
# Per table and attempt. Readers queue behind a waiting lock, so one attempt stays below PostgreSQL's deadlock_timeout
# (1 s): in a deadlock with a request this attempt gives up, never the request.
LOCK_TIMEOUT_MS = 300
RETRY_PAUSE_SECONDS = 0.3
GIVE_UP_AFTER_SECONDS = 15.0
_NOT_NOW = frozenset({"55P03", "40P01"})  # lock_not_available, deadlock_detected


class _LockTables(ExecutableDDLElement):
    inherit_cache = False

    def __init__(self, tables: tuple[Table, ...]) -> None:
        self.tables = tables


def _lock_tables_sql(element: _LockTables, compiler, **_options) -> str:
    names = ", ".join(compiler.preparer.format_table(table) for table in element.tables)
    return f"LOCK TABLE {names} IN ACCESS EXCLUSIVE MODE"


compiles(_LockTables, "postgresql")(_lock_tables_sql)


async def _try_lock(db: AsyncSession) -> bool:
    earlier = (await db.execute(select(func.current_setting("lock_timeout")))).scalar_one()
    try:
        async with db.begin_nested():
            # ``set_config(..., true)`` is ``SET LOCAL``; a failed attempt takes it back with its savepoint.
            await db.execute(select(func.set_config("lock_timeout", f"{LOCK_TIMEOUT_MS}ms", True)))
            await db.execute(_LockTables(CATALOG_TABLES))
            await db.execute(select(func.set_config("lock_timeout", earlier, True)))
    except DBAPIError as error:
        if getattr(error.orig, "sqlstate", None) in _NOT_NOW:
            return False
        raise
    return True


async def lock_role_catalog(db: AsyncSession) -> bool:
    if db.get_bind().dialect.name != "postgresql":
        return True
    if (await db.execute(select(func.current_setting("transaction_isolation")))).scalar_one() != "read committed":
        return False  # A snapshot from before the lock would hide the edits the lock waited for.
    give_up_at = time.monotonic() + GIVE_UP_AFTER_SECONDS
    while not await _try_lock(db):
        if time.monotonic() >= give_up_at:
            return False
        await asyncio.sleep(RETRY_PAUSE_SECONDS)
    return True


__all__ = ["lock_role_catalog"]
