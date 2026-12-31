"""Whether the database has exactly the schema this code was built for, held for as long as the caller works on it."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager
from functools import lru_cache
from pathlib import Path

from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

logger = logging.getLogger(__name__)

_MIGRATIONS = Path(__file__).resolve().parents[2] / "alembic"
# The shared side of the lock alembic/env.py takes exclusively: a migration waits for the work in progress, and no
# work starts while one runs or waits.
SCHEMA_LOCK_SQL = "SELECT pg_try_advisory_xact_lock_shared(hashtext('octryx.schema'))"


@lru_cache(maxsize=1)
def _expected_heads() -> frozenset[str]:
    config = Config()
    config.set_main_option("script_location", str(_MIGRATIONS).replace("%", "%%"))
    config.set_main_option("path_separator", "os")
    return frozenset(ScriptDirectory.from_config(config).get_heads())


async def _is_ready(connection: AsyncConnection) -> bool:
    if connection.dialect.name == "postgresql" and not await connection.scalar(text(SCHEMA_LOCK_SQL)):
        logger.info("Database schema not ready: a migration is running")
        return False
    current = await connection.run_sync(lambda sync: MigrationContext.configure(sync).get_current_heads())
    if frozenset(current) != _expected_heads():
        logger.info("Database schema not ready: it is not at this version's migration head")
        return False
    return True


@asynccontextmanager
async def hold_ready_schema(engine: AsyncEngine) -> AsyncIterator[bool]:
    async with AsyncExitStack() as stack:
        try:
            # The open transaction owns the lock until the caller leaves the block.
            connection = await stack.enter_async_context(engine.connect())
            ready = await _is_ready(connection)
        except (OSError, SQLAlchemyError) as error:
            logger.warning("Database schema not ready: %s", type(error).__name__)
            ready = False
        yield ready


__all__ = ["SCHEMA_LOCK_SQL", "hold_ready_schema"]
