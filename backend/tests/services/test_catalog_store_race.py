"""Two administrators changing the same workspace integration at once, each on its own connection to a migrated
database: exactly one wins, the other gets a conflict (SQLite, and PostgreSQL with ``OCTRYX_TEST_POSTGRES_URL``)."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from pathlib import Path

import pytest
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.db.core import configure_sqlite_connections
from app.services.integration_catalog.store import RevisionConflict, entries, remove, save
from tests.alembic_model_parity_support import DIALECTS, migrated_database
from tests.support.alembic_upgrade_support import insert_row

USER, WORKSPACE, KEY = "user-0001", "workspace-0001", "octryx.conflict-markers"
WRITERS = 4


def _seed(connection: Connection) -> None:
    insert_row(connection, "users", id=USER, username="demo-owner", email="owner@example.invalid",
               password_hash="synthetic", auth_source="local", account_type="human")
    insert_row(connection, "projects", id=WORKSPACE, name="demo-shop", source_type="local", is_system=False,
               access_mode="team")


async def _save(db: AsyncSession, expected: int, entry_id: str | None) -> None:
    await save(db, WORKSPACE, KEY, enabled=True, manifest_digest="a" * 64, version="1.0.0", settings={},
               permissions=[], capabilities=["review.check"],
               expected_revision=expected, expected_id=entry_id, actor_id=USER)


async def _remove(db: AsyncSession, expected: int, entry_id: str | None) -> None:
    await remove(db, WORKSPACE, KEY, expected_revision=expected, expected_id=entry_id)


async def _race(url: str) -> list:
    engine = create_async_engine(url)
    configure_sqlite_connections(engine)
    maker = async_sessionmaker(engine, expire_on_commit=False)

    async def attempt(write: Callable[[AsyncSession, int, str | None], Awaitable[None]], expected: int,
                      entry_id: str | None) -> str:
        async with maker() as db:
            try:
                await write(db, expected, entry_id)
                await asyncio.sleep(0.02)  # the others write while this change is not committed yet
                await db.commit()
            except RevisionConflict:
                return "conflict"
            return "saved"

    async def together(write, expected: int) -> tuple[list[str], list[int]]:
        async with maker() as db:
            entry_id = next((row.id for row in await entries(db, WORKSPACE)), None)
        outcomes = sorted(await asyncio.gather(*(attempt(write, expected, entry_id) for _ in range(WRITERS))))
        async with maker() as db:
            return outcomes, [row.revision for row in await entries(db, WORKSPACE)]

    try:
        return [await together(_save, 0), await together(_save, 1), await together(_remove, 2)]
    finally:
        await engine.dispose()


@pytest.mark.parametrize("dialect", DIALECTS)
def test_exactly_one_of_several_simultaneous_changes_wins(dialect: str, tmp_path: Path) -> None:
    with migrated_database(dialect, tmp_path) as database:
        database.run(_seed)
        results = asyncio.run(_race(database.url))
    one_winner = ["conflict"] * (WRITERS - 1) + ["saved"]
    assert results == [(one_winner, [1]), (one_winner, [2]), (one_winner, [])]
