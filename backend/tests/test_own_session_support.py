"""The own_sessions fixture gives the process its real session factory back, whatever the fixture teardown order."""

import pytest

from app.db import core as db_core
from tests.own_session_support import own_sessions  # noqa: F401 - used by name


@pytest.fixture(scope="module", autouse=True)
def _factory_restored_after_the_test():
    # Module scope: checked after every function fixture (client, monkeypatch, own_sessions) is torn down.
    original = db_core.async_session_factory
    yield
    leaked = db_core.async_session_factory
    db_core.async_session_factory = original
    assert leaked is original, "own_sessions left a finished test's session factory installed"


@pytest.mark.asyncio
@pytest.mark.usefixtures("own_sessions")
async def test_own_sessions_replaces_the_factory_only_for_its_test(db):
    async with db_core.async_session_factory() as session:
        assert session is not db
