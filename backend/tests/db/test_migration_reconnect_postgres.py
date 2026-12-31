"""Interrupt only the upgrade we start in a new disposable database."""

import asyncio
import os
import sys

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from tests.alembic_model_parity_support import BACKEND_DIR, head_revision, requires_postgres, scratch_database


@requires_postgres
def test_upgrade_head_reconnects_after_losing_its_schema_lock_waiter(tmp_path):
    with scratch_database("postgresql", tmp_path) as database:
        asyncio.run(_exercise_upgrade(database.url))


async def _exercise_upgrade(url):
    engine = create_async_engine(url)
    try:
        async with engine.connect() as observer:
            await observer.execute(text("SELECT pg_advisory_xact_lock(hashtext('octryx.schema'))"))
            process = await asyncio.create_subprocess_exec(
                sys.executable,
                "-m",
                "alembic",
                "upgrade",
                "head",
                cwd=BACKEND_DIR,
                env={**os.environ, "DATABASE_URL": url},
            )
            try:
                async with asyncio.timeout(60):
                    while process.returncode is None:
                        # The only other session in this scratch database must be blocked by us.
                        waiter = await observer.scalar(
                            text("""
                            SELECT pid FROM pg_locks WHERE locktype = 'advisory' AND NOT granted
                            AND database = (SELECT oid FROM pg_database WHERE datname = current_database())
                            AND pg_backend_pid() = ANY(pg_blocking_pids(pid))
                        """)
                        )
                        if waiter:
                            assert await observer.scalar(text("SELECT pg_terminate_backend(:pid)"), {"pid": waiter})
                            break
                        await asyncio.sleep(0.1)
                    else:
                        raise AssertionError("upgrade exited before reaching the schema lock")
                await observer.rollback()
                assert await asyncio.wait_for(process.wait(), timeout=120) == 0
                assert await observer.scalar(text("SELECT version_num FROM alembic_version")) == head_revision()
            finally:
                if process.returncode is None:
                    process.kill()
                    await process.wait()
    finally:
        await engine.dispose()
