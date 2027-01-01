"""The device channel stays truthful under faults."""

from __future__ import annotations

import asyncio
import threading
import time

import pytest
from sqlalchemy import func, select

from app.models import AuditLog, UserDevice
from app.models.security.device import DEVICE_STATUS_REVOKED
from app.services.devices import channel as channel_module
from app.services.devices import channel_drain, channel_protocol
from app.services.devices.channel import DeviceChannelSession
from app.services.devices.channel_protocol import CLOSE_INTERNAL, CLOSE_REVOKED, ChannelHandlers
from app.services.devices.credential import revoke_device_grant
from app.services.devices.hub import device_hub, device_revoked
from tests.conftest import shared_test_session_factory
from tests.devices.device_support import FakeSocket, keyed_device, signed_hello, user_named

# As in production, every channel block opens its own database session.
pytestmark = pytest.mark.committed_db


class FlakyHandlers(ChannelHandlers):
    def __init__(self, failures: int | None) -> None:
        self.failures = failures
        self.calls = 0
        self.healthy_rounds = 0

    async def tick(self, db, connection) -> None:
        self.calls += 1
        if self.failures is None or self.calls <= self.failures:
            raise RuntimeError("database unavailable")
        self.healthy_rounds += 1


class MidStatementHandlers(ChannelHandlers):

    def __init__(self) -> None:
        self.started, self.release = threading.Event(), threading.Event()
        self.ticker: asyncio.Task | None = None
        self.disconnects: list[str] = []

    def _hold(self) -> int:
        self.started.set()
        return int(self.release.wait(10))

    async def tick(self, db, connection) -> None:
        self.ticker = asyncio.current_task()
        (await db.get(UserDevice, connection.device_id)).name = "Written by the tick"
        await db.flush()
        raw = await (await db.connection()).get_raw_connection()
        await raw.driver_connection.create_function("hold_statement", 0, self._hold)
        await db.scalar(select(func.hold_statement()))

    async def disconnected(self, db, device_id: str) -> None:
        self.disconnects.append(device_id)


@pytest.fixture(autouse=True)
def _fast_ticks(monkeypatch):
    monkeypatch.setattr(channel_module, "TICK_SECONDS", 0.01)
    monkeypatch.setattr(channel_module, "TICK_BACKOFF_MAX_SECONDS", 0.02, raising=False)
    device_hub.clear()
    yield
    device_hub.clear()


async def _connected(db, handlers, *, clock=time.time):
    user = await user_named(db, "device-owner")
    device, private, token = await keyed_device(db, user)
    await db.commit()
    socket = FakeSocket()
    session = DeviceChannelSession(socket, token=token, session_factory=shared_test_session_factory,
                                   handlers=handlers, clock=clock)
    task = asyncio.create_task(session.run())
    challenge = await socket.next()
    await socket.incoming.put(signed_hello(private, device.id, challenge["body"]["nonce"]))
    assert (await socket.next())["type"] == "welcome"
    return device, socket, session, task


async def _until(predicate, seconds: float = 3.0) -> None:
    deadline = time.monotonic() + seconds
    while not predicate():
        assert time.monotonic() < deadline, "condition not reached"
        await asyncio.sleep(0.01)


@pytest.mark.asyncio
async def test_device_channel_tick_failure_is_survived_and_the_ticker_keeps_running(db):
    handlers = FlakyHandlers(failures=2)
    device, socket, session, task = await _connected(db, handlers)

    await _until(lambda: handlers.healthy_rounds >= 3)  # the ticker went on after two failing rounds

    assert socket.closed is None and not task.done()
    assert device_hub.connected(device.id)
    await socket.incoming.put(None)
    await asyncio.wait_for(task, 2)


async def _disconnects_recorded(db, device_id: str) -> int:
    return len((await db.scalars(select(AuditLog.id).where(
        AuditLog.resource_id == device_id, AuditLog.action == "device.channel.disconnected"))).all())


@pytest.mark.asyncio
@pytest.mark.parametrize("ended_by", ["disconnect", "shutdown"])
async def test_a_tick_inside_a_statement_finishes_before_the_channel_ends(db, ended_by):
    # Cancelling a statement after a write leaves SQLite locked, and the cleanup itself could not write any more.
    handlers = MidStatementHandlers()
    device, socket, session, task = await _connected(db, handlers)
    await _until(handlers.started.is_set)
    try:
        if ended_by == "disconnect":
            await socket.incoming.put(None)
        else:
            task.cancel()
        await _until(session.connection.closed.is_set)
        assert not handlers.ticker.cancelling() and handlers.disconnects == []
    finally:
        handlers.release.set()
    await asyncio.wait({task}, timeout=5)

    assert task.done() and task.cancelled() is (ended_by == "shutdown")
    assert handlers.ticker.done() and not handlers.ticker.cancelled()
    assert handlers.disconnects == [device.id]
    assert not device_hub.connected(device.id)
    assert await db.scalar(select(UserDevice.name).where(UserDevice.id == device.id)) == "Written by the tick"
    assert await _disconnects_recorded(db, device.id) == 1


@pytest.mark.asyncio
async def test_a_tick_that_never_ends_is_cancelled_after_the_grace_and_the_disconnect_is_recorded(db, monkeypatch):
    monkeypatch.setattr(channel_drain, "STOP_GRACE_SECONDS", 0.05)
    entered, cancelled = asyncio.Event(), []

    class StuckHandlers(ChannelHandlers):
        async def tick(self, db, connection) -> None:
            entered.set()
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                cancelled.append(connection.device_id)
                raise

    device, socket, _session, task = await _connected(db, StuckHandlers())
    await asyncio.wait_for(entered.wait(), 2)
    await socket.incoming.put(None)
    await asyncio.wait_for(task, 5)

    assert cancelled == [device.id]
    assert await _disconnects_recorded(db, device.id) == 1


@pytest.mark.asyncio
async def test_device_channel_tick_failure_that_persists_closes_the_socket_so_the_device_reconnects(db,
                                                                                                    monkeypatch):
    monkeypatch.setattr(channel_module, "TICK_FAILURES_MAX", 3, raising=False)
    handlers = FlakyHandlers(failures=None)
    device, socket, _session, task = await _connected(db, handlers)

    await asyncio.wait_for(task, 3)

    assert socket.closed == (CLOSE_INTERNAL, "device_channel_error")
    assert handlers.calls == 3
    assert not device_hub.connected(device.id)


@pytest.mark.asyncio
async def test_device_channel_tick_task_that_dies_closes_the_socket(db, monkeypatch):
    async def broken_tick_loop(self, connection):
        raise RuntimeError("bug outside the per-round guard")

    monkeypatch.setattr(DeviceChannelSession, "_tick_loop", broken_tick_loop)
    device, socket, _session, task = await _connected(db, ChannelHandlers())

    await asyncio.wait_for(task, 2)

    assert socket.closed == (CLOSE_INTERNAL, "device_channel_error")
    assert not device_hub.connected(device.id)


@pytest.mark.asyncio
async def test_a_connection_whose_tick_stopped_succeeding_is_not_counted_as_connected(db):
    device, socket, session, task = await _connected(db, ChannelHandlers())
    assert device_hub.connected(device.id)

    session.connection.last_tick_at = time.monotonic() - channel_protocol.STALE_AFTER_SECONDS - 1
    assert not device_hub.connected(device.id)
    assert device_hub.attached(device.id) is session.connection
    await device_revoked(device.id)
    await asyncio.wait_for(task, 2)
    assert socket.closed == (CLOSE_REVOKED, "revoke")


class _Clock:
    def __init__(self) -> None:
        self.now = time.time()

    def __call__(self) -> float:
        return self.now


@pytest.mark.asyncio
async def test_a_revoked_grant_closes_as_a_token_problem_not_as_a_revocation(db):
    clock = _Clock()
    device, socket, session, task = await _connected(db, ChannelHandlers(), clock=clock)

    await revoke_device_grant(db, device.grant_id)  # a refresh replay ended the grant; the device is active
    await db.commit()
    clock.now += channel_module.RECHECK_SECONDS + 1
    await asyncio.wait_for(task, 2)

    assert socket.closed == (1000, "device_grant_revoked")
    sent = []
    while not socket.outgoing.empty():
        sent.append(socket.outgoing.get_nowait()["type"])
    assert "revoke" not in sent


@pytest.mark.asyncio
async def test_a_revoked_device_still_closes_as_revoke(db):
    clock = _Clock()
    device, socket, session, task = await _connected(db, ChannelHandlers(), clock=clock)

    device.status = DEVICE_STATUS_REVOKED
    await db.commit()
    clock.now += channel_module.RECHECK_SECONDS + 1
    await asyncio.wait_for(task, 2)

    assert socket.closed == (CLOSE_REVOKED, "revoke")


@pytest.mark.asyncio
async def test_a_failing_recheck_is_retried_on_the_next_round_not_skipped_for_thirty_seconds(db, monkeypatch):
    clock = _Clock()
    device, socket, session, task = await _connected(db, ChannelHandlers(), clock=clock)
    original = session._credential
    calls: list[str] = []

    async def flaky_credential(token):
        calls.append(token)
        if len(calls) == 1:
            raise RuntimeError("database unavailable")
        return await original(token)

    monkeypatch.setattr(session, "_credential", flaky_credential)
    device.status = DEVICE_STATUS_REVOKED
    await db.commit()
    clock.now += channel_module.RECHECK_SECONDS + 1
    await asyncio.wait_for(task, 2)  # no further clock advance needed: the failed check runs again

    assert len(calls) == 2
    assert socket.closed == (CLOSE_REVOKED, "revoke")
