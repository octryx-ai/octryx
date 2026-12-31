"""Work may start only on the exact schema of the running code, and a migration waits for work in progress."""

import asyncio

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.db.schema_readiness import SCHEMA_LOCK_SQL, hold_ready_schema
from tests.alembic_model_parity_support import BACKEND_DIR, head_revision, migrated_database, requires_postgres


async def _ready(engine) -> bool:
    async with hold_ready_schema(engine) as ready:
        return ready


@pytest.mark.parametrize(("revision", "expected"), [
    (None, False), ("", False), ("older", False), ("newer", False), ("head", True),
])
async def test_only_the_exact_head_is_ready(tmp_path, revision, expected):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'schema.db'}")
    try:
        async with engine.begin() as connection:
            if revision is not None:
                await connection.execute(text("CREATE TABLE alembic_version (version_num VARCHAR(64))"))
            if revision:
                value = head_revision() if revision == "head" else revision
                await connection.execute(text("INSERT INTO alembic_version VALUES (:value)"), {"value": value})
        assert await _ready(engine) is expected
    finally:
        await engine.dispose()


async def test_an_unreachable_database_is_not_ready(tmp_path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'missing' / 'schema.db'}")
    try:
        assert await _ready(engine) is False
    finally:
        await engine.dispose()


async def test_a_failure_of_the_work_is_not_reported_as_a_schema_problem(tmp_path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'schema.db'}")
    try:
        with pytest.raises(OSError, match="work"):
            async with hold_ready_schema(engine):
                raise OSError("work")
    finally:
        await engine.dispose()


def test_the_worker_and_the_migration_use_the_same_lock():
    key = "hashtext('octryx.schema')"
    assert key in SCHEMA_LOCK_SQL
    assert f"pg_advisory_xact_lock({key})" in (BACKEND_DIR / "alembic/env.py").read_text()


@requires_postgres
def test_a_job_and_a_migration_exclude_each_other(tmp_path):
    with migrated_database("postgresql", tmp_path) as database:
        asyncio.run(_exclusion(database.url))


async def _exclusion(url):
    engine = create_async_engine(url)
    exclusive = text("SELECT pg_try_advisory_xact_lock(hashtext('octryx.schema'))")
    try:
        async with engine.connect() as migration:
            async with hold_ready_schema(engine) as ready:
                assert ready
                assert not await migration.scalar(exclusive)
            assert await migration.scalar(exclusive)
            assert await _ready(engine) is False
            await migration.rollback()
            assert await _ready(engine)
    finally:
        await engine.dispose()
