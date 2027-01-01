from __future__ import annotations

import asyncio
import os
import sys
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine, create_async_engine
from sqlalchemy.pool import NullPool

from tests.knowledge_retention_postgres_support import requires_postgres
from tests.support.postgres_env import postgres_url

pytestmark = [pytest.mark.asyncio, requires_postgres]

BACKEND = Path(__file__).resolve().parents[3]
# A migrator imports the whole model set before it connects.
DEADLINE_SECONDS = 90
POLL_SECONDS = 0.05

HOLD_SCHEMA_LOCK = text("SELECT pg_advisory_xact_lock(hashtext('octryx.schema'))")
HOLD_REVISION_TABLE = text("LOCK TABLE alembic_version IN ACCESS EXCLUSIVE MODE")
REVISIONS = text("SELECT version_num FROM alembic_version")
# A one-argument advisory key is split over classid and objid, with objsubid 1.
SCHEMA_LOCK_PIDS = text(
    "SELECT pid FROM pg_locks WHERE locktype = 'advisory' AND objsubid = 1 AND granted = :granted"
    " AND database = (SELECT oid FROM pg_database WHERE datname = current_database())"
    " AND ((classid::bigint << 32) | objid::bigint) = hashtext('octryx.schema')::bigint"
)
REVISION_TABLE_LOCKS = text(
    "SELECT granted FROM pg_locks WHERE pid = :pid AND locktype = 'relation'"
    " AND database = (SELECT oid FROM pg_database WHERE datname = current_database())"
    " AND relation = 'alembic_version'::regclass"
)


def _expected_heads() -> set[str]:
    config = Config()
    config.set_main_option("script_location", str(BACKEND / "alembic"))
    return set(ScriptDirectory.from_config(config).get_heads())


async def _values(observer: AsyncConnection, statement, **parameters) -> list:
    return list((await observer.execute(statement, parameters)).scalars())


async def _until(condition: Callable[[], Awaitable[bool]], description: str) -> None:
    async def poll() -> None:
        while not await condition():
            await asyncio.sleep(POLL_SECONDS)

    try:
        await asyncio.wait_for(poll(), timeout=DEADLINE_SECONDS)
    except TimeoutError:
        pytest.fail(f"never observed: {description}")


async def _only_schema_lock_pid(observer: AsyncConnection, *, granted: bool) -> int:
    async def present() -> bool:
        return bool(await _values(observer, SCHEMA_LOCK_PIDS, granted=granted))

    await _until(present, f"a schema lock with granted={granted}")
    (pid,) = await _values(observer, SCHEMA_LOCK_PIDS, granted=granted)
    return pid


async def _until_blocked_on_revision_read(observer: AsyncConnection, pid: int) -> None:
    async def blocked() -> bool:
        return await _values(observer, REVISION_TABLE_LOCKS, pid=pid) == [False]

    await _until(blocked, "the schema lock owner waiting to read alembic_version")
    assert await _values(observer, SCHEMA_LOCK_PIDS, granted=True) == [pid]


async def _exit_code(process: asyncio.subprocess.Process) -> int:
    return await asyncio.wait_for(process.wait(), timeout=DEADLINE_SECONDS)


@asynccontextmanager
async def _migrators() -> AsyncIterator[Callable[[], Awaitable[asyncio.subprocess.Process]]]:
    started: list[asyncio.subprocess.Process] = []

    async def start() -> asyncio.subprocess.Process:
        # Output is discarded: a connection error can quote the database URL.
        process = await asyncio.create_subprocess_exec(
            sys.executable, "-m", "alembic", "upgrade", "head",
            cwd=BACKEND,
            env={**os.environ, "DATABASE_URL": postgres_url("LEDGER_POSTGRES_URL")},
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )
        started.append(process)
        return process

    try:
        yield start
    finally:
        for process in started:
            if process.returncode is None:
                process.kill()
            await process.wait()


@asynccontextmanager
async def _database_at_head() -> AsyncIterator[tuple[AsyncEngine, AsyncConnection]]:
    engine = create_async_engine(postgres_url("LEDGER_POSTGRES_URL"), poolclass=NullPool)
    try:
        async with engine.connect() as connection:
            observer = await connection.execution_options(isolation_level="AUTOCOMMIT")
            heads = _expected_heads()
            assert set(await _values(observer, REVISIONS)) == heads, "the test database must already be at head"
            yield engine, observer
            assert set(await _values(observer, REVISIONS)) == heads
    finally:
        await engine.dispose()


async def test_a_migrator_waits_for_the_schema_lock_and_runs_after_a_rollback():
    async with _database_at_head() as (engine, observer), _migrators() as start, engine.connect() as holder:
        await holder.execute(HOLD_SCHEMA_LOCK)
        migrator = await start()

        waiting = await _only_schema_lock_pid(observer, granted=False)
        assert await _values(observer, REVISION_TABLE_LOCKS, pid=waiting) == []
        assert migrator.returncode is None

        await holder.rollback()
        assert await _exit_code(migrator) == 0
        assert await _values(observer, SCHEMA_LOCK_PIDS, granted=True) == []


@pytest.mark.parametrize("interruption", ["process", "connection"])
async def test_a_second_migrator_takes_over_when_the_first_is_killed(interruption):
    async with _database_at_head() as (engine, observer), _migrators() as start, engine.connect() as blocker:
        # Nobody can read the revision, so each migrator stops exactly where it first tries to.
        await blocker.execute(HOLD_REVISION_TABLE)
        first = await start()
        first_pid = await _only_schema_lock_pid(observer, granted=True)
        await _until_blocked_on_revision_read(observer, first_pid)

        second = await start()
        second_pid = await _only_schema_lock_pid(observer, granted=False)
        assert second_pid != first_pid
        # A migrator that read the revision before locking would be waiting on this table instead.
        assert await _values(observer, REVISION_TABLE_LOCKS, pid=second_pid) == []

        if interruption == "process":
            first.kill()
            assert await _exit_code(first) != 0
            # With client_connection_check_interval=0, PostgreSQL can only observe
            # the closed client socket once the blocked statement resumes.
        else:
            assert await _values(observer, text("SELECT pg_terminate_backend(:pid)"), pid=first_pid) == [True]
            await _until_blocked_on_revision_read(observer, second_pid)
            # An upgrade to head reconnects and queues behind the new lock owner.
            retry_pid = await _only_schema_lock_pid(observer, granted=False)
            assert retry_pid not in {first_pid, second_pid}
            assert await _values(observer, REVISION_TABLE_LOCKS, pid=retry_pid) == []
            assert first.returncode is None

        assert second.returncode is None
        await blocker.rollback()
        assert await _exit_code(second) == 0
        if interruption == "connection":
            assert await _exit_code(first) == 0
        assert await _values(observer, SCHEMA_LOCK_PIDS, granted=True) == []
