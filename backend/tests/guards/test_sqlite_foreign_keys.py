from __future__ import annotations

import uuid

import pytest
from sqlalchemy import insert, text
from sqlalchemy.exc import IntegrityError

from app.db import core as db_core
from app.models import Session
from tests.conftest import shared_test_session_factory


async def _foreign_keys(connection) -> int:
    return int((await connection.execute(text("PRAGMA foreign_keys"))).scalar_one())


@pytest.mark.asyncio
async def test_every_test_and_product_connection_enforces_foreign_keys():
    async with shared_test_session_factory() as first, shared_test_session_factory() as second:
        assert [await _foreign_keys(first), await _foreign_keys(second)] == [1, 1]
    test_engine = shared_test_session_factory.kw["bind"]
    for engine in (test_engine, db_core.independent_write_engine(test_engine), db_core.async_engine):
        if engine.dialect.name != "sqlite":
            continue
        async with engine.connect() as connection:
            assert await _foreign_keys(connection) == 1, engine.url


@pytest.mark.asyncio
async def test_a_row_whose_key_points_nowhere_is_refused(db):
    orphan = insert(Session).values(id=str(uuid.uuid4()), user_id=str(uuid.uuid4()), agent_type="diagnosis",
                                    status="active")
    with pytest.raises(IntegrityError, match="FOREIGN KEY"):
        await db.execute(orphan)


@pytest.mark.asyncio
async def test_the_seeded_baseline_holds_no_dangling_key(db):
    assert (await db.execute(text("PRAGMA foreign_key_check"))).all() == []
