"""A retry is safe only for a fresh, transactional deployment upgrade."""

import asyncio
from unittest.mock import AsyncMock

import pytest
from asyncpg import CannotConnectNowError, ConnectionDoesNotExistError, InvalidPasswordError, UndefinedTableError
from sqlalchemy.exc import DBAPIError

from app.db.migration_retry import upgrade_with_reconnect


@pytest.fixture
def pause(monkeypatch):
    sleep = AsyncMock()
    monkeypatch.setattr(asyncio, "sleep", sleep)
    return sleep


async def test_lost_transaction_then_recovery_then_success(pause, caplog):
    lost = DBAPIError("private statement", None, ConnectionDoesNotExistError("private detail"))
    upgrade = AsyncMock(side_effect=[lost, CannotConnectNowError(), None])
    await upgrade_with_reconnect(upgrade)
    assert upgrade.await_count == 3
    assert [call.args[0] for call in pause.await_args_list] == [2, 4]
    assert "private" not in caplog.text


@pytest.mark.parametrize(
    "failure",
    [ConnectionRefusedError(), InvalidPasswordError(), UndefinedTableError(), ValueError(), asyncio.CancelledError()],
)
async def test_other_failures_propagate_immediately(pause, failure):
    upgrade = AsyncMock(side_effect=failure)
    with pytest.raises(type(failure)) as info:
        await upgrade_with_reconnect(upgrade)
    assert info.value is failure
    upgrade.assert_awaited_once()
    pause.assert_not_awaited()


async def test_persistent_outage_fails_within_the_retry_budget(pause):
    upgrade = AsyncMock(side_effect=[CannotConnectNowError()] + [ConnectionRefusedError()] * 7)
    with pytest.raises(ConnectionRefusedError):
        await upgrade_with_reconnect(upgrade)
    assert upgrade.await_count == 8
    assert sum(call.args[0] for call in pause.await_args_list) == 120
