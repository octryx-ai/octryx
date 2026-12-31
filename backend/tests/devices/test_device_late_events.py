"""An ended device turn stays ended: delayed events, also those a reconnect replays, are kept as evidence only."""

from __future__ import annotations

from datetime import timedelta

import pytest
from sqlalchemy import func, select, update

from app.models import DeviceJob, DeviceJobApproval, DeviceJobEvent, Message, TurnTrace
from app.services.devices.channel_protocol import RESULT_STORED
from app.services.devices.job_events import apply_event
from app.services.devices.job_recovery import fail_stalled_turns
from app.services.devices.jobs import mark_lost_jobs, start_turn
from app.services.devices.jobs_channel import DeviceJobHandlers
from app.time_utils import utc_now
from tests.conftest import shared_test_session_factory
from tests.devices.device_support import RecordingConnection, chat_session, device_with_grant, user_named

pytestmark = pytest.mark.asyncio
FOLDER = "/home/sample/src"


class _Turn:
    def __init__(self, db, user, device, session) -> None:
        self.db, self.user, self.device, self.session = db, user, device, session
        self.handlers, self.connection, self.seq = DeviceJobHandlers(), RecordingConnection(device.id), 0
        self.job: DeviceJob | None = None

    async def start(self, prompt: str = "Fix it") -> DeviceJob:
        self.job = await start_turn(self.db, owner_user_id=self.user.id, device=self.device,
                                    session_id=self.session.id, workspace_id=self.session.project_id, folder=FOLDER,
                                    profile="governed", prompt=prompt)
        await self.handlers.tick(self.db, self.connection)
        return self.job

    async def event(self, message_type: str, **body) -> None:
        self.seq += 1
        message = {"type": message_type, "stream": self.job.id, "seq": self.seq, "body": body}
        assert await self.handlers.stream_event(self.db, self.connection, message) == RESULT_STORED

    async def stall(self) -> None:
        await self.db.execute(update(DeviceJob).where(DeviceJob.id == self.job.id)
                              .values(updated_at=utc_now() - timedelta(minutes=11)))
        await self.db.refresh(self.job)
        assert await fail_stalled_turns(self.db, device_id=self.device.id) == [self.job]

    async def lose(self) -> None:
        await self.handlers.disconnected(self.db, self.device.id)
        self.job.disconnected_at = utc_now() - timedelta(minutes=6)
        assert await mark_lost_jobs(self.db) == [self.job]

    def state(self) -> tuple:
        return self.job.status, self.job.turn_state, self.job.status_reason, self.job.finished_at

    async def count(self, model) -> int:
        return (await self.db.execute(select(func.count()).select_from(model))).scalar_one()


@pytest.fixture
async def turn(db):
    user = await user_named(db, "late-owner")
    device, _ = await device_with_grant(db, user)
    running = _Turn(db, user, device, await chat_session(db, user))
    job = await running.start()
    await running.event("job_accepted", turn_id=job.turn_id)
    return running


@pytest.mark.parametrize("end", ["stall", "lose"])
@pytest.mark.parametrize("answer", ["turn_finished", "job_rejected", "job_failed"])
async def test_a_late_answer_after_a_reconnect_never_replaces_the_recorded_end(turn, end, answer):
    await getattr(turn, end)()
    before, messages, traces = turn.state(), await turn.count(Message), await turn.count(TurnTrace)
    await turn.handlers.welcome_streams(turn.db, turn.device)
    turn.connection.sent.clear()
    await turn.handlers.tick(turn.db, turn.connection)
    assert turn.connection.sent == [("cancel", {"job_id": turn.job.id, "turn_id": turn.job.turn_id})]

    await turn.event(answer, turn_id=turn.job.turn_id, status="success", reason="late", result_text="Late answer")
    assert turn.state() == before and turn.job.stop_state is None  # the device reported the end it was asked for
    assert (await turn.count(Message), await turn.count(TurnTrace)) == (messages, traces)
    kept = (await turn.db.execute(select(DeviceJobEvent).where(DeviceJobEvent.type == answer))).scalar_one()
    assert kept.body["result_text"] == "Late answer"


@pytest.mark.parametrize("end", ["stall", "lose"])
async def test_a_late_start_or_question_never_revives_an_ended_turn(turn, end):
    await getattr(turn, end)()
    before, turn.job.stop_state = turn.state(), None
    await turn.event("approval_request", turn_id=turn.job.turn_id, approval_id="r1", tool="Bash")
    await turn.event("job_event", turn_id=turn.job.turn_id, kind="session", claude_session_id="cs-late")
    assert await turn.count(DeviceJobApproval) == 0 and turn.job.claude_session_id is None
    await turn.event("job_accepted", turn_id=turn.job.turn_id)
    assert turn.state() == before and turn.job.stop_state == "pending"  # it runs there: the device is asked to stop


@pytest.mark.parametrize(("message_type", "body"), [
    ("turn_finished", {"status": "success", "result_text": "old"}),
    ("job_failed", {"reason": "old"}),
    ("approval_request", {"approval_id": "r-old", "tool": "Bash"}),
    ("job_event", {"kind": "session", "claude_session_id": "cs-old"}),
])
async def test_an_event_of_the_previous_turn_never_touches_the_newer_turn_of_the_job(turn, message_type, body):
    old = turn.job.turn_id
    await turn.stall()
    job = await turn.start("again")
    assert job.id == turn.job.id and job.turn_id != old
    await turn.event("job_accepted", turn_id=job.turn_id)
    before = turn.state()
    await turn.event(message_type, turn_id=old, **body)
    assert turn.state() == before and job.claude_session_id is None
    assert await turn.count(DeviceJobApproval) == 0


async def test_an_event_without_a_turn_id_still_reaches_the_running_turn(turn):
    await turn.event("approval_request", approval_id="r1", tool="Bash")
    assert await turn.count(DeviceJobApproval) == 1
    await turn.event("job_failed", reason="crashed")
    assert turn.job.status == "failed" and turn.job.status_reason == "crashed"


@pytest.mark.committed_db
async def test_an_answer_that_read_the_running_job_loses_against_a_committed_loss(db):
    user = await user_named(db, "late-owner")
    device, _ = await device_with_grant(db, user)
    running = _Turn(db, user, device, await chat_session(db, user))
    job = await running.start()
    await running.event("job_accepted", turn_id=job.turn_id)
    job.disconnected_at = utc_now() - timedelta(minutes=6)
    await db.commit()
    async with shared_test_session_factory() as other:
        assert [lost.id for lost in await mark_lost_jobs(other)] == [job.id]
        await other.commit()
    assert job.status == "running"  # what this session still remembers
    await apply_event(db, job, "turn_finished", {"turn_id": job.turn_id, "status": "success", "result_text": "late"},
                      limits={})
    await db.commit()
    async with shared_test_session_factory() as other:
        stored = await other.get(DeviceJob, job.id)
        assert (stored.status, stored.status_reason) == ("device_lost", "device_offline")
        assert (await other.execute(select(Message).where(Message.session_id == job.session_id))).first() is None
