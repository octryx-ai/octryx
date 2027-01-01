"""A waiting seat call ends with its turn: a stalled turn at once, an answer at the deadline is taken."""

from __future__ import annotations

from datetime import timedelta

import pytest
import pytest_asyncio
from sqlalchemy import update

from app.models import DeviceJob, Session
from app.services.devices.job_recovery import fail_stalled_turns
from app.services.devices.jobs import start_turn
from app.services.devices.seat_call import ANSWER_KEY, REQUEST_KEY, SeatCallError, finish_call
from app.time_utils import utc_now
from tests.devices.device_support import chat_session, device_with_grant, user_named


@pytest_asyncio.fixture
async def call(db):
    user = await user_named(db, "device-owner")
    device, _ = await device_with_grant(db, user)
    thread = await chat_session(db, user)
    job = await start_turn(db, owner_user_id=user.id, device=device, session_id=thread.id,
                           workspace_id=thread.project_id, folder="/home/sample/src", profile="seat", prompt="Call")
    job.status, job.turn_state = "running", "accepted"
    thread.metadata_ = {REQUEST_KEY: {"turn_id": job.turn_id}}
    await db.commit()
    return job, thread


class _Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.now += seconds


async def _write(db, model, row_id, **values):
    await db.execute(update(model).where(model.id == row_id).values(**values)
                     .execution_options(synchronize_session=False))


def _before_the_lock(db, monkeypatch, change):
    refresh = db.refresh

    async def locking(row, *args, with_for_update=None, **kwargs):
        if with_for_update:
            await change()
        await refresh(row, *args, with_for_update=with_for_update, **kwargs)

    monkeypatch.setattr(db, "refresh", locking)


@pytest.mark.asyncio
async def test_a_stalled_turn_ends_the_call_without_waiting_for_its_timeout(db, call):
    job, thread = call
    clock = _Clock()

    async def stall(seconds: float) -> None:
        await clock.sleep(seconds)
        await _write(db, DeviceJob, job.id, updated_at=utc_now() - timedelta(minutes=11))
        await fail_stalled_turns(db, device_id=job.device_id)

    with pytest.raises(SeatCallError) as raised:
        await finish_call(db, job, thread, timeout=300, sleep=stall, clock=clock)
    assert raised.value.reason == "seat_turn_failed:turn_stalled"
    assert clock.now < 10 and job.stop_state == "pending"
    assert REQUEST_KEY not in thread.metadata_


@pytest.mark.asyncio
async def test_an_answer_committed_at_the_deadline_is_returned_and_not_stopped(db, call, monkeypatch):
    job, thread = call
    clock = _Clock()
    answer = {"turn_id": job.turn_id, "text": "in time"}

    async def finish():
        await _write(db, Session, thread.id, metadata_={ANSWER_KEY: answer})
        await _write(db, DeviceJob, job.id, status="idle", turn_state="done")

    _before_the_lock(db, monkeypatch, finish)
    assert await finish_call(db, job, thread, timeout=1, sleep=clock.sleep, clock=clock) == answer
    assert (job.status, job.turn_state, job.stop_state) == ("idle", "done", None)


@pytest.mark.asyncio
async def test_a_newer_turn_at_the_deadline_is_not_stopped(db, call, monkeypatch):
    job, thread = call
    clock = _Clock()
    _before_the_lock(db, monkeypatch, lambda: _write(db, DeviceJob, job.id, turn_id="newer"))
    with pytest.raises(SeatCallError) as raised:
        await finish_call(db, job, thread, timeout=1, sleep=clock.sleep, clock=clock)
    assert raised.value.reason.startswith("seat_turn_failed:")
    assert (job.turn_id, job.status, job.stop_state) == ("newer", "running", None)


@pytest.mark.asyncio
async def test_a_turn_without_an_answer_is_stopped_at_the_deadline(db, call):
    job, thread = call
    clock = _Clock()
    with pytest.raises(SeatCallError) as raised:
        await finish_call(db, job, thread, timeout=5, sleep=clock.sleep, clock=clock)
    assert raised.value.reason == "seat_timeout"
    assert (job.status, job.stop_state) == ("running", "pending")
