"""A chat whose cursor no longer fits the session's event log recovers every offer that still stands."""

import pytest
from sqlalchemy import delete

from app.models import DeviceJob, SessionEvent, User
from app.services.auth.tokens import create_session_stream_token
from app.services.devices.jobs_channel import EVENT_TYPE
from app.services.devices.turn_offers import record_turn_offer
from app.services.session.stream import serve_session_stream_websocket
from tests.scripted_pool_support import scripted_pool  # noqa: F401 - fixture
from tests.test_workflow_run_turn_offers import _ChatSocket, _continued, _offers
from tests.workflow_run_octryx_continuation_support import _hub  # noqa: F401 - fixture

pytestmark = [pytest.mark.asyncio, pytest.mark.usefixtures("scripted_pool")]
AHEAD = "000000000050"


async def _connect(db, user_id: str, session_id: str, after: str, *, token_session: str | None = None) -> _ChatSocket:
    token = create_session_stream_token(user_id=user_id, session_id=token_session or session_id)
    socket = _ChatSocket(token=token, after=after, ack="1")
    await serve_session_stream_websocket(db=db, session_id=session_id, websocket=socket)
    return socket


def _delivered(socket: _ChatSocket) -> list[tuple[str, str]]:
    return [(item["cursor"], item["eventId"]) for item in socket.sent if item["type"] == EVENT_TYPE]


async def test_a_cursor_ahead_of_the_log_replays_the_retained_offers_with_stable_ids(db):
    admin, _device, thread, _run, _job = await _continued(db)
    await db.commit()
    [row] = await _offers(db, thread.id)
    expected = [(row.event_index, row.id)]
    user_id, session_id = admin.id, thread.id

    first = await _connect(db, user_id, session_id, AHEAD)
    again = await _connect(db, user_id, session_id, AHEAD)

    assert _delivered(first) == _delivered(again) == expected
    assert first.sent[-1] == {"type": "offers_synced", "cursor": expected[0][0]}
    assert _delivered(await _connect(db, user_id, session_id, expected[0][0])) == []


async def test_an_offer_recorded_after_the_log_was_emptied_reaches_the_old_cursor(db):
    admin, _device, thread, _run, job = await _continued(db)
    await db.execute(delete(SessionEvent).where(SessionEvent.session_id == thread.id))
    db.expunge_all()
    await db.commit()
    user_id, session_id, job_id = admin.id, thread.id, job.id

    emptied = await _connect(db, user_id, session_id, AHEAD)
    assert _delivered(emptied) == []
    assert emptied.sent[-1] == {"type": "offers_synced", "cursor": "000000000000"}

    job = await db.get(DeviceJob, job_id)
    row = await record_turn_offer(db, job)  # numbering starts over, below the cursor the chat still holds
    expected = [(row.event_index, row.id)]
    await db.commit()
    assert _delivered(await _connect(db, user_id, session_id, AHEAD)) == expected


async def test_a_cursor_older_than_the_retained_log_gets_everything_retained(db):
    admin, _device, thread, _run, _job = await _continued(db)
    [row] = await _offers(db, thread.id)
    row.event_index = "000000000040"  # events 1 to 39 are gone
    await db.commit()
    expected = [(row.event_index, row.id)]
    assert _delivered(await _connect(db, admin.id, thread.id, "000000000003")) == expected


async def test_events_of_another_type_still_count_as_the_head_of_the_log(db):
    admin, _device, thread, _run, _job = await _continued(db)
    db.add(SessionEvent(session_id=thread.id, event_type="other", event_index=AHEAD))
    await db.commit()
    assert _delivered(await _connect(db, admin.id, thread.id, AHEAD)) == []


async def test_a_stale_cursor_opens_nothing_without_access(db):
    admin, _device, thread, _run, _job = await _continued(db)
    stranger = User(username="stranger", email="stranger@example.com", password_hash="unused", is_active=True)
    db.add(stranger)
    await db.commit()
    admin_id, stranger_id, session_id = admin.id, stranger.id, thread.id

    foreign = await _connect(db, stranger_id, session_id, AHEAD)
    mismatched = await _connect(db, admin_id, session_id, AHEAD, token_session="another-session")
    for refused in (foreign, mismatched):
        assert refused.closed and refused.closed[0] == 1008 and refused.sent == []


async def test_a_reused_cursor_is_only_current_for_the_same_event(db):
    admin, _device, thread, _run, _job = await _continued(db)
    await db.commit()
    [row] = await _offers(db, thread.id)
    user_id, session_id = admin.id, thread.id
    expected = [(row.event_index, row.id)]
    for anchor, delivered in ((row.id, []), ("previous-log", expected)):
        token = create_session_stream_token(user_id=user_id, session_id=session_id)
        socket = _ChatSocket(token=token, after=row.event_index, afterEventId=anchor, ack="1")
        await serve_session_stream_websocket(db=db, session_id=session_id, websocket=socket)
        assert _delivered(socket) == delivered
