"""Code that opens its own session commits its own work, never the test's open savepoint."""

from contextlib import asynccontextmanager

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import core as db_core


@pytest.fixture
def own_sessions(client, db):
    @asynccontextmanager
    async def factory():
        async with AsyncSession(bind=await db.connection(), expire_on_commit=False,
                                join_transaction_mode="create_savepoint") as session:
            yield session

    # Its own patch, undone before ``client`` restores the real factory: the shared ``monkeypatch`` is older than
    # ``client``, so its later undo would put the finished test's factory back for the rest of the process.
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(db_core, "async_session_factory", factory)
        yield
