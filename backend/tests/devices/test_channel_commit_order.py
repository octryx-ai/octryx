"""The device and open chats hear about a turn only once the channel's transaction is committed."""

from __future__ import annotations

from datetime import timedelta

import pytest

from app.services.devices.channel import DeviceChannelSession
from app.services.devices.channel_protocol import DeviceChannelConnection
from app.services.devices.hub import device_hub
from app.services.devices.job_state import STATUS_WAITING
from app.services.devices.jobs import stop_active_jobs
from app.services.devices.jobs_channel import DeviceJobHandlers
from app.time_utils import utc_now
from tests.devices.device_support import SharedSession
from tests.devices.test_runner_pool import _runners_on  # noqa: F401 - fixture
from tests.devices.test_runner_queue_publish import (  # noqa: F401 - fixtures
    _delivered,
    _own_transaction,
    _waiting,
    published,
)


class LoggedSocket:
    def __init__(self, log: list[str]) -> None:
        self.log, self.sent, self.broken, self.closed = log, [], False, False

    async def send_json(self, data) -> None:
        if self.broken:
            raise RuntimeError("socket gone")
        self.log.append(data["type"])
        self.sent.append(data)

    async def close(self, code: int = 1000, reason: str = "") -> None:
        self.closed = True


@pytest.fixture
def channel(db, monkeypatch):
    log: list[str] = []
    commit = db.commit

    async def logged_commit() -> None:
        await commit()
        log.append("commit")

    def opened(device, handlers=None):
        monkeypatch.setattr(db, "commit", logged_commit)
        socket = LoggedSocket(log)
        session = DeviceChannelSession(socket, token="", session_factory=SharedSession(db),
                                       handlers=handlers or DeviceJobHandlers())
        device.last_seen_at = utc_now()
        session.lease.take(device, None)  # the handshake's part: this connection owns the device
        session._last_recheck = session._last_seen = session.clock()
        connection = DeviceChannelConnection(socket, device, user_id=device.owner_user_id, token_expires_at=0)
        device_hub._connections[device.id] = connection
        return session, connection, socket

    yield opened
    device_hub.clear()


@pytest.mark.asyncio
async def test_a_claimed_turn_is_offered_only_after_its_commit_and_once(
        client, db, auth_headers, auth_user, published, channel):  # noqa: F811
    runner, _project, job = await _waiting(client, db, auth_headers, auth_user, published)
    session, connection, socket = channel(runner)
    assert await session._tick(connection)
    assert socket.log == ["commit", "job_offer"]
    assert socket.sent[0]["body"]["job_id"] == job.id
    await db.refresh(job)
    assert (job.device_id, job.turn_state) == (runner.id, "sent")
    assert await session._tick(connection)
    assert socket.log == ["commit", "job_offer", "commit"]


@pytest.mark.asyncio
async def test_a_failed_commit_offers_nothing_and_the_next_tick_offers_the_turn_once(
        client, db, auth_headers, auth_user, published, channel, monkeypatch):  # noqa: F811
    runner, _project, job = await _waiting(client, db, auth_headers, auth_user, published)
    session, connection, socket = channel(runner)
    working = db.commit
    await working()  # the connection's ownership stamp is stored before the failure
    socket.log.clear()

    async def failing_commit() -> None:
        raise RuntimeError("database unavailable")

    monkeypatch.setattr(db, "commit", failing_commit)
    with pytest.raises(RuntimeError, match="database unavailable"):
        await session._tick(connection)
    await db.rollback()
    await _delivered()
    assert socket.sent == [] and published == []
    await db.refresh(job)
    await db.refresh(runner)
    assert (job.status, job.device_id) == (STATUS_WAITING, None)

    monkeypatch.setattr(db, "commit", working)
    assert await session._tick(connection)
    assert socket.log == ["commit", "job_offer"]


@pytest.mark.asyncio
async def test_a_turn_the_socket_lost_after_the_commit_is_offered_again_on_reconnect(
        client, db, auth_headers, auth_user, published, channel):  # noqa: F811
    runner, _project, job = await _waiting(client, db, auth_headers, auth_user, published)
    session, connection, socket = channel(runner)
    socket.broken = True
    assert await session._tick(connection) is False
    assert connection.closed.is_set() and socket.closed

    session, connection, socket = channel(runner)
    async with session._for_turns(db, runner.id):
        assert job.id in await session.handlers.welcome_streams(db, runner)
    await db.commit()
    assert await session._tick(connection)
    assert [item["body"]["job_id"] for item in socket.sent] == [job.id]


@pytest.mark.asyncio
async def test_a_stop_is_sent_after_its_commit(
        client, db, auth_headers, auth_user, published, channel):  # noqa: F811
    runner, _project, job = await _waiting(client, db, auth_headers, auth_user, published)
    session, connection, socket = channel(runner)
    assert await session._tick(connection)
    await stop_active_jobs(db, actor_id=auth_user.id, reason="stopped_by_owner")
    await db.commit()
    socket.log.clear()
    assert await session._tick(connection)
    assert socket.log == ["commit", "cancel"]


@pytest.mark.asyncio
async def test_device_events_are_published_after_the_commit_in_order(
        client, db, auth_headers, auth_user, published, channel):  # noqa: F811
    runner, _project, job = await _waiting(client, db, auth_headers, auth_user, published)
    session, connection, _socket = channel(runner)
    assert await session._tick(connection)
    await _delivered()
    published.clear()
    async with session._for_turns(db, runner.id):
        for seq, kind in ((1, "job_accepted"), (2, "job_event")):
            await session.handlers.stream_event(db, connection, {
                "type": kind, "stream": job.id, "seq": seq, "body": {"turn_id": job.turn_id, "kind": "text"}})
    await _delivered()
    assert published == []
    await db.commit()
    await _delivered()
    assert [(payload["seq"], payload["eventType"], payload["job"]["status"]) for _session, payload in published] == [
        (1, "job_accepted", "running"), (2, "job_event", "running")]


@pytest.mark.asyncio
async def test_a_stalled_turn_is_published_only_when_its_end_is_committed(
        client, db, auth_headers, auth_user, published, channel):  # noqa: F811
    runner, _project, job = await _waiting(client, db, auth_headers, auth_user, published)
    session, connection, _socket = channel(runner)
    assert await session._tick(connection)
    job.updated_at = utc_now() - timedelta(days=1)
    await db.commit()
    await _delivered()
    published.clear()
    handlers = DeviceJobHandlers()
    async with session._for_turns(db, runner.id):
        await handlers._stalled(db, runner.id)
    await _delivered()
    assert published == []
    await db.commit()
    await _delivered()
    assert [payload["eventType"] for _session, payload in published] == ["turn_stalled"]
