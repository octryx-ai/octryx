"""A continuation's offered turn is durable: stored with the run's own commit, published only after it, replayed to a
reconnecting chat from its cursor, applied once when delivered twice, and never handed to another device."""

from __future__ import annotations

import asyncio

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.websockets import WebSocketDisconnect

from app.models import DeviceJob, Message, SessionEvent, UserDevice, WorkflowRun, WorkflowRunEvent
from app.services.auth.tokens import create_session_stream_token
from app.services.devices import turn_offers
from app.services.devices.channel_protocol import RESULT_DUPLICATE, RESULT_STORED
from app.services.devices.hub import device_hub
from app.services.devices.jobs_channel import EVENT_TYPE, DeviceJobHandlers
from app.services.session.stream import serve_session_stream_websocket
from app.services.workflow_runs.octryx.continuation_marker import CONTEXT_KEY, PROVENANCE
from app.services.workflow_runs.octryx.turn_offered import offered_after_commit
from tests.devices.device_support import RecordingConnection, device_with_grant
from tests.scripted_pool_support import scripted_pool  # noqa: F401 - fixture
from tests.workflow_run_octryx_continuation_support import _confirm, _device_run, _hub, _jobs  # noqa: F401

pytestmark = pytest.mark.usefixtures("scripted_pool")
START = "0"


class _ChatSocket:
    def __init__(self, **query: str) -> None:
        self.query_params = query
        self.sent: list[dict] = []
        self.closed: tuple[int, str] | None = None

    async def accept(self) -> None:
        pass

    async def send_json(self, payload: dict) -> None:
        self.sent.append(payload)

    async def receive_text(self) -> str:
        raise WebSocketDisconnect

    async def close(self, code: int = 1000, reason: str = "") -> None:
        self.closed = (code, reason)


@pytest.fixture
def published(monkeypatch) -> list[tuple[str, dict]]:
    seen: list[tuple[str, dict]] = []

    async def publish(session_id, event_type, payload=None, **_kwargs):
        if event_type == EVENT_TYPE:
            seen.append((session_id, dict(payload or {})))

    monkeypatch.setattr(turn_offers.session_stream_manager, "publish", publish)
    return seen


async def _continued(db):
    admin, device, thread, run = await _device_run(db)
    await _confirm(db, run, admin)
    [job] = await _jobs(db, thread)
    return admin, device, thread, run, job


async def _offers(db, session_id: str) -> list[SessionEvent]:
    return list((await db.execute(select(SessionEvent).where(
        SessionEvent.session_id == session_id, SessionEvent.event_type == turn_offers.EVENT_TURN_OFFERED)
        .order_by(SessionEvent.event_index))).scalars())


async def _replay(db, session_id: str, after: str = START) -> list[dict]:
    return await turn_offers.replay_turn_offers(db, session_id, after=turn_offers.parse_cursor(after))


async def _count(db, model, *where) -> int:
    return int((await db.execute(select(func.count()).select_from(model).where(*where))).scalar_one())


def _sent_offers(connection: RecordingConnection) -> list[dict]:
    return [body for kind, body in connection.sent if kind == "job_offer"]


async def _event(db, handlers, connection, job, seq: int, message_type: str, **body):
    return await handlers.stream_event(db, connection, {"type": message_type, "stream": job.id, "seq": seq,
                                                        "body": body})


@pytest.mark.asyncio
@pytest.mark.committed_db
async def test_a_crash_right_after_the_commit_loses_neither_the_turn_nor_its_chat_event(db, monkeypatch):
    monkeypatch.setattr(turn_offers, "_publish_committed", lambda _session: None)  # the process dies before this
    _admin, device, thread, run, job = await _continued(db)
    await db.commit()
    await db.close()
    device_hub.clear()

    async with AsyncSession(db.bind, expire_on_commit=False) as restarted:
        stored = await restarted.get(WorkflowRun, run.id)
        assert stored.context[CONTEXT_KEY]["state"] == "started" and stored.context[CONTEXT_KEY]["job_id"] == job.id
        [payload] = await _replay(restarted, thread.id)
        assert (payload["eventType"], payload["job"]["id"], payload["job"]["turn_id"]) == (
            "turn_offered", job.id, job.turn_id)

        connection = RecordingConnection(device.id)
        device_hub._connections[device.id] = connection
        handlers = DeviceJobHandlers()
        await handlers.welcome_streams(restarted, await restarted.get(UserDevice, device.id))
        await handlers.tick(restarted, connection)
        await restarted.commit()
        [offer] = _sent_offers(connection)
        assert (offer["job_id"], offer["turn_id"], offer["workflow_run_id"]) == (job.id, job.turn_id, run.id)


@pytest.mark.asyncio
async def test_the_chat_hears_of_the_turn_only_after_the_commit_with_its_cursor(db, published):
    _admin, _device, thread, _run, job = await _continued(db)
    await asyncio.sleep(0)
    assert published == []

    await db.commit()
    await asyncio.sleep(0)
    [(session_id, payload)] = published
    [row] = await _offers(db, thread.id)
    assert session_id == thread.id and payload["job"]["id"] == job.id
    assert (payload["cursor"], payload["eventId"]) == (row.event_index, row.id)
    [replayed] = await _replay(db, thread.id)
    assert (replayed["cursor"], replayed["eventId"]) == (row.event_index, row.id)  # the chat can drop the repeat


@pytest.mark.asyncio
async def test_the_same_turn_is_recorded_and_published_once(db, published):
    _admin, _device, thread, _run, job = await _continued(db)
    await offered_after_commit(db, job.id)
    await db.commit()
    await offered_after_commit(db, job.id)
    await db.commit()
    await asyncio.sleep(0)
    assert len(await _offers(db, thread.id)) == 1 and len(published) == 1


@pytest.mark.asyncio
async def test_a_rolled_back_offer_is_neither_stored_nor_published(db, published):
    _admin, _device, thread, _run, job = await _continued(db)
    await db.commit()
    await asyncio.sleep(0)
    published.clear()

    with pytest.raises(ValueError, match="undone"):
        async with db.begin_nested():
            job.turn_id = "turn-undone"
            await offered_after_commit(db, job.id)
            raise ValueError("undone")
    await db.commit()
    await asyncio.sleep(0)
    assert published == [] and len(await _offers(db, thread.id)) == 1


@pytest.mark.asyncio
async def test_a_reconnecting_chat_gets_what_follows_its_cursor(db, published):
    admin, _device, thread, _run, job = await _continued(db)
    await db.commit()
    [first] = await _offers(db, thread.id)
    token = create_session_stream_token(user_id=admin.id, session_id=thread.id)

    async def connect(**query: str) -> _ChatSocket:
        socket = _ChatSocket(token=token, **query)
        await serve_session_stream_websocket(db=db, session_id=thread.id, websocket=socket)
        return socket

    synced = (await connect(after=START, ack="1")).sent
    assert synced[-1] == {"type": "offers_synced", "cursor": first.event_index}
    missed = (await connect(after=START)).sent
    assert [message["type"] for message in missed] == ["connected", EVENT_TYPE]
    assert missed[1]["sessionId"] == thread.id and missed[1]["cursor"] == first.event_index
    assert [message["type"] for message in (await connect(after=first.event_index)).sent] == ["connected"]
    assert [message["type"] for message in (await connect()).sent] == ["connected"]  # no cursor: nothing to resume

    job = await db.get(DeviceJob, job.id)
    job.turn_id = "turn-next"
    await offered_after_commit(db, job.id)
    resumed = (await connect(after=first.event_index)).sent
    assert [message["job"]["turn_id"] for message in resumed[1:]] == ["turn-next"]
    assert resumed[1]["cursor"] > first.event_index
    assert len((await connect(after=START)).sent) == 2  # one current state per job, not one per past turn

    refused = await connect(after="not-a-cursor")
    assert refused.closed == (1008, "stream_cursor_invalid") and refused.sent == []


@pytest.mark.asyncio
async def test_a_turn_delivered_twice_runs_and_answers_once(db):
    _admin, device, thread, run, job = await _continued(db)
    handlers, connection = DeviceJobHandlers(), RecordingConnection(device.id)
    await handlers.tick(db, connection)
    await handlers.welcome_streams(db, await db.get(UserDevice, device.id))  # reconnected before it could accept
    await handlers.tick(db, connection)
    first, second = _sent_offers(connection)
    turn_id = first["turn_id"]
    assert (second["job_id"], second["turn_id"]) == (job.id, turn_id)

    assert await _event(db, handlers, connection, job, 1, "job_accepted", turn_id=turn_id) == RESULT_STORED
    assert await _event(db, handlers, connection, job, 1, "job_accepted", turn_id=turn_id) == RESULT_DUPLICATE
    assert await _event(db, handlers, connection, job, 2, "job_accepted", turn_id=turn_id) == RESULT_STORED
    finished = {"turn_id": turn_id, "status": "success", "result_text": "Half of it is done."}
    await _event(db, handlers, connection, job, 3, "turn_finished", **finished)

    async def state() -> tuple:
        return (job.status, job.turn_state, job.turn_count, run.status, run.current_node_id,
                await _count(db, WorkflowRunEvent, WorkflowRunEvent.run_id == run.id),
                await _count(db, Message, Message.session_id == thread.id, Message.role == "assistant"),
                await _count(db, Message, Message.session_id == thread.id,
                             Message.idempotency_key.like(f"{PROVENANCE}:%")))

    once = await state()
    assert once[-2:] == (1, 1)
    # The second delivery's own events carry new sequence numbers: stored, but the settled turn stays settled.
    assert await _event(db, handlers, connection, job, 4, "job_accepted", turn_id=turn_id) == RESULT_STORED
    assert await _event(db, handlers, connection, job, 5, "turn_finished", **finished) == RESULT_STORED
    assert await _event(db, handlers, connection, job, 6, "job_rejected", turn_id=turn_id,
                        reason="device_busy") == RESULT_STORED
    assert await state() == once


@pytest.mark.asyncio
async def test_another_device_neither_receives_nor_accepts_the_turn(db):
    admin, device, thread, _run, job = await _continued(db)
    other, _ = await device_with_grant(db, admin, name="Other device")
    handlers, foreign = DeviceJobHandlers(), RecordingConnection(other.id)
    messages = await _count(db, Message, Message.session_id == thread.id)

    assert await handlers.welcome_streams(db, other) == {}
    await handlers.tick(db, foreign)
    assert _sent_offers(foreign) == []
    for seq, message_type in ((1, "job_accepted"), (2, "turn_finished")):
        assert await _event(db, handlers, foreign, job, seq, message_type, turn_id=job.turn_id, status="success",
                            result_text="Not from this device.") == RESULT_DUPLICATE
    assert (job.device_id, job.status, job.turn_state, job.last_event_seq) == (device.id, "offered", "pending", 0)
    assert await _count(db, Message, Message.session_id == thread.id) == messages

    assert len(await _replay(db, thread.id)) == 1
    stored = await db.get(DeviceJob, job.id)
    stored.device_id = other.id  # the recorded offer names the device it was made to
    await db.flush()
    assert await _replay(db, thread.id) == []


@pytest.mark.asyncio
async def test_earlier_offer_survives_many_later_events_for_missing_jobs(db, published):
    _, _, thread, _, job = await _continued(db)
    for index in range(2, 204):
        db.add(SessionEvent(session_id=thread.id, event_type=turn_offers.EVENT_TURN_OFFERED,
                            event_index=str(index).zfill(12), details={"job_id": f"removed-{index}"}))
    await db.flush()
    [offer] = await _replay(db, thread.id)
    assert offer["job"]["turn_id"] == job.turn_id


@pytest.mark.asyncio
async def test_websocket_releases_database_before_waiting_for_messages(db, published):
    admin, _, thread, _, _ = await _continued(db)
    await db.commit()
    token = create_session_stream_token(user_id=admin.id, session_id=thread.id)

    held = []

    class IdleSocket(_ChatSocket):
        async def receive_text(self):
            held.append(db.in_transaction())
            raise WebSocketDisconnect

    await serve_session_stream_websocket(db=db, session_id=thread.id, websocket=IdleSocket(token=token, after=START))
    assert held == [False]
