"""One device, two API replicas: only the newest connection delivers turns and stores events, and a reconnect during a
delivery neither loses nor repeats the turn. Each replica has its own database sessions."""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace

import pytest
import pytest_asyncio
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.models import DeviceJob, DeviceJobEvent, Project, Session, UserDevice
from app.services.devices import channel
from app.services.devices.channel import DeviceChannelSession
from app.services.devices.channel_protocol import CLOSE_REPLACED, envelope
from app.services.devices.hub import DeviceHub
from app.services.devices.jobs import start_turn
from app.services.devices.jobs_channel import DeviceJobHandlers
from app.services.policy_evaluation import runtime as policy_runtime
from tests.alembic_model_parity_support import DIALECTS, migrated_database, requires_postgres
from tests.devices.device_support import FakeSocket, keyed_device, signed_hello, user_named

BOUND_S = 15


@pytest.fixture(scope="module", params=DIALECTS)
def database(request, tmp_path_factory: pytest.TempPathFactory) -> Iterator[object]:
    with migrated_database(request.param, Path(tmp_path_factory.mktemp("replica-handoff"))) as migrated:
        yield migrated


@pytest_asyncio.fixture
async def factory(database, monkeypatch):
    async def skip(*, force: bool) -> None:
        return None

    monkeypatch.setattr(policy_runtime, "_maintain", skip)  # its upkeep opens the application's own database
    engine = create_async_engine(database.url)
    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()


class Replica:
    def __init__(self, target, factory, monkeypatch, handlers=None) -> None:
        monkeypatch.setattr(channel, "device_hub", DeviceHub())  # another process: it knows no other connection
        self.target, self.socket = target, FakeSocket()
        self.session = DeviceChannelSession(self.socket, token=target.token, session_factory=factory,
                                            handlers=handlers or DeviceJobHandlers())

    async def connect(self) -> Replica:
        task = asyncio.create_task(self.session._handshake())
        challenge = await self.socket.next(BOUND_S)
        await self.socket.incoming.put(signed_hello(self.target.private, self.target.device_id,
                                                    challenge["body"]["nonce"], service_kind=self.target.kind))
        self.connection = await asyncio.wait_for(task, BOUND_S)
        self.session._last_recheck = self.session._last_seen = self.session.clock()  # as its tick loop starts
        self.welcome = (await self.socket.next(BOUND_S))["body"]
        return self

    async def tick(self) -> bool:
        return await self.session._tick(self.connection)

    async def event(self, seq: int, message_type: str, **body) -> None:
        await self.session._dispatch(self.connection, envelope(
            message_type, {"turn_id": self.target.turn_id, **body}, stream=self.target.job_id, seq=seq))

    def sent(self) -> list[str]:
        return [self.socket.outgoing.get_nowait()["type"] for _ in range(self.socket.outgoing.qsize())]


async def _target(factory, kind: str = "launchd") -> SimpleNamespace:
    async with factory() as db:
        name = f"handoff-{uuid.uuid4().hex[:8]}"
        user = await user_named(db, name)
        device, private, token = await keyed_device(db, user)
        device.service_kind = kind
        project = Project(name=name)
        db.add(project)
        await db.flush()
        chat = Session(user_id=user.id, project_id=project.id, agent_type="diagnosis", metadata_={})
        db.add(chat)
        await db.flush()
        job = await start_turn(db, owner_user_id=user.id, device=device, session_id=chat.id, workspace_id=project.id,
                               folder="/home/sample/src", profile="governed", prompt="Run the tests")
        await db.commit()
        return SimpleNamespace(device_id=device.id, private=private, token=token, kind=kind, job_id=job.id,
                               turn_id=job.turn_id)


async def _job(factory, target) -> tuple[DeviceJob, int]:
    async with factory() as db:
        events = await db.scalar(select(func.count()).select_from(DeviceJobEvent).where(
            DeviceJobEvent.job_id == target.job_id))
        return await db.get(DeviceJob, target.job_id), events


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["launchd", "runner"])
async def test_a_replaced_connection_delivers_nothing_and_the_new_one_offers_the_turn_once(
        factory, monkeypatch, kind):
    target = await _target(factory, kind)
    old = await Replica(target, factory, monkeypatch).connect()
    new = await Replica(target, factory, monkeypatch).connect()
    assert await old.tick() is False
    assert old.sent() == [] and old.socket.closed[0] == CLOSE_REPLACED
    assert await new.tick() and await new.tick()
    assert new.sent() == ["job_offer"]


@pytest.mark.asyncio
async def test_a_reconnect_between_the_commit_and_the_send_moves_the_turn_to_the_new_connection(factory, monkeypatch):
    target = await _target(factory)
    taken: list[Replica] = []

    class Reconnecting(AsyncSession):
        async def commit(self) -> None:
            await super().commit()
            if armed and not taken:
                taken.append(Replica(target, factory, monkeypatch))
                await taken[0].connect()

    armed = False
    old = await Replica(target, async_sessionmaker(factory.kw["bind"], class_=Reconnecting, expire_on_commit=False),
                        monkeypatch).connect()
    armed = True
    assert await old.tick() is False
    [new] = taken
    assert old.sent() == [] and old.socket.closed[0] == CLOSE_REPLACED
    assert await new.tick()
    assert new.sent() == ["job_offer"]


@pytest.mark.asyncio
async def test_an_event_on_the_replaced_connection_is_not_acknowledged_and_its_replay_is_stored_once(
        factory, monkeypatch):
    target = await _target(factory)
    old = await Replica(target, factory, monkeypatch).connect()
    assert await old.tick()
    assert old.sent() == ["job_offer"]
    new = await Replica(target, factory, monkeypatch).connect()
    assert new.welcome["streams"] == {target.job_id: 0}

    await old.event(1, "job_accepted")
    assert old.sent() == [] and old.socket.closed[0] == CLOSE_REPLACED
    job, events = await _job(factory, target)
    assert (job.last_event_seq, events) == (0, 0)

    await new.event(1, "job_accepted")
    await new.event(1, "job_accepted")
    assert new.sent() == ["ack", "ack"]
    assert await new.tick()
    assert new.sent() == []  # accepted: not offered again
    job, events = await _job(factory, target)
    assert (job.status, job.turn_state, job.last_event_seq, events) == ("running", "accepted", 1, 1)


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["launchd", "runner"])
async def test_the_end_of_a_replaced_connection_leaves_the_job_connected(factory, monkeypatch, kind):
    target = await _target(factory, kind)
    old = await Replica(target, factory, monkeypatch).connect()
    new = await Replica(target, factory, monkeypatch).connect()
    await old.session._disconnect(old.connection)
    assert (await _job(factory, target))[0].disconnected_at is None
    await new.session._disconnect(new.connection)
    assert (await _job(factory, target))[0].disconnected_at is not None
    async with factory() as db:  # "last seen" stays readable for a person's own device
        assert ((await db.get(UserDevice, target.device_id)).last_seen_at is None) == (kind == "runner")


@pytest.mark.asyncio
async def test_a_live_connection_keeps_its_ownership_across_state_reports_and_heartbeats(factory, monkeypatch):
    target = await _target(factory)
    only = await Replica(target, factory, monkeypatch).connect()
    for _ in range(3):
        await only.session._dispatch(only.connection, envelope("state", {"client_version": "9.9.9"}))
        only.session._last_seen = float("-inf")
        assert await only.tick()
    assert only.sent() == ["job_offer"] and only.socket.closed is None


@requires_postgres
@pytest.mark.asyncio
async def test_a_handshake_during_a_delivery_waits_for_it_and_offers_the_turn_again(factory, monkeypatch):
    if factory.kw["bind"].dialect.name != "postgresql":
        pytest.skip("row locks")
    target = await _target(factory)
    marked, go = asyncio.Event(), asyncio.Event()

    class Held(DeviceJobHandlers):
        async def tick(self, db, connection) -> None:
            await super().tick(db, connection)  # stored as sent, not committed yet
            marked.set()
            await go.wait()

    old = await Replica(target, factory, monkeypatch, Held()).connect()
    delivery = asyncio.create_task(old.tick())
    await asyncio.wait_for(marked.wait(), BOUND_S)
    new = Replica(target, factory, monkeypatch)
    handshake = asyncio.create_task(new.connect())
    done, _pending = await asyncio.wait({handshake}, timeout=0.5)
    assert not done  # it cannot read the turn's state while the old replica changes it
    go.set()
    await asyncio.wait_for(asyncio.gather(delivery, handshake), BOUND_S)
    assert await new.tick()
    assert new.sent() == ["job_offer"]
    assert await old.tick() is False


@requires_postgres
@pytest.mark.asyncio
async def test_the_same_event_on_both_connections_at_once_is_stored_once(factory, monkeypatch):
    if factory.kw["bind"].dialect.name != "postgresql":
        pytest.skip("row locks")
    target = await _target(factory)
    old = await Replica(target, factory, monkeypatch).connect()
    assert await old.tick()
    new = await Replica(target, factory, monkeypatch).connect()
    old.sent()
    await asyncio.wait_for(asyncio.gather(old.event(1, "job_accepted"), new.event(1, "job_accepted"),
                                          new.event(1, "job_accepted")), BOUND_S)
    assert old.sent() == [] and new.sent() == ["ack", "ack"]
    job, events = await _job(factory, target)
    assert (job.turn_state, job.last_event_seq, events) == ("accepted", 1, 1)
