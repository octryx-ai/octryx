"""An API restart must wait for the current migration owner before reading the schema head."""

import asyncio
import threading

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from tests.alembic_model_parity_support import migrate, migrated_database, requires_postgres


@requires_postgres
def test_concurrent_migration_waits_for_database_lock(tmp_path):
    with migrated_database("postgresql", tmp_path) as database:
        asyncio.run(_check_serialization(database.url))


async def _check_serialization(url):
    engine = create_async_engine(url)
    started = threading.Event()

    def upgrade():
        with pytest.MonkeyPatch.context() as patch:
            started.set()
            migrate(url, patch)

    try:
        async with engine.begin() as owner:
            await owner.execute(text("SELECT pg_advisory_xact_lock(hashtext('octryx.schema'))"))
            task = asyncio.create_task(asyncio.to_thread(upgrade))
            assert await asyncio.to_thread(started.wait, 10)
            for _ in range(100):
                if task.done():
                    await task
                    pytest.fail("migration skipped the database lock")
                waiting = await owner.scalar(text(
                    "SELECT count(*) FROM pg_locks WHERE locktype = 'advisory' "
                    "AND database = (SELECT oid FROM pg_database WHERE datname = current_database()) "
                    "AND NOT granted AND pg_backend_pid() = ANY(pg_blocking_pids(pid))"
                ))
                if waiting:
                    break
                await asyncio.sleep(0.05)
            assert waiting == 1
        await asyncio.wait_for(task, 10)
    finally:
        await engine.dispose()
