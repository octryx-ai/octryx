"""A stall check decides on the turn as it is once the job is locked, not on what it read before."""

from __future__ import annotations

from datetime import timedelta

import pytest
import pytest_asyncio
from sqlalchemy import func, select, update

from app.models import AuditLog, DeviceJob, DeviceJobApproval
from app.services.devices import workspace_policy
from app.services.devices.job_recovery import fail_stalled_turns
from app.services.devices.jobs import start_turn
from app.time_utils import utc_now
from tests.devices.device_support import chat_session, device_with_grant, user_named

OLD = timedelta(minutes=11)


@pytest_asyncio.fixture
async def silent(db):
    user = await user_named(db, "device-owner")
    device, _ = await device_with_grant(db, user)
    chat = await chat_session(db, user)
    job = await start_turn(db, owner_user_id=user.id, device=device, session_id=chat.id, workspace_id=chat.project_id,
                           folder="/home/sample/src", profile="governed", prompt="Fix it")
    await _write(db, job, status="running", turn_state="accepted", updated_at=utc_now() - OLD)
    await db.refresh(job)
    return job


async def _write(db, job, **values):
    values.setdefault("updated_at", utc_now())
    await db.execute(update(DeviceJob).where(DeviceJob.id == job.id).values(**values)
                     .execution_options(synchronize_session=False))


def _during_the_check(monkeypatch, change) -> list[str]:
    happened: list[str] = []

    async def setting(_db, _workspace_id, key):
        if not happened:
            happened.append(key)
            await change()
        return 10

    monkeypatch.setattr(workspace_policy, "workspace_device_setting", setting)
    return happened


@pytest.mark.asyncio
@pytest.mark.parametrize("committed", [
    {"status": "idle", "turn_state": "done"},
    {"status": "idle", "turn_state": "done", "updated_at": utc_now() - OLD},
    {"status": "offered", "turn_state": "pending", "turn_id": "newer", "turn_count": 2},
    {"status": "running", "turn_state": "accepted", "turn_id": "newer", "turn_count": 2},
    {"status": "idle", "turn_state": "done", "turn_id": "newer", "turn_count": 2},
    {"last_event_seq": 7},
], ids=["finished", "finished-same-clock", "newer-turn-offered", "newer-turn-running", "newer-turn-finished",
        "new-event"])
async def test_what_was_committed_during_the_check_is_kept(db, silent, monkeypatch, committed):
    happened = _during_the_check(monkeypatch, lambda: _write(db, silent, **committed))
    assert await fail_stalled_turns(db, device_id=silent.device_id) == []
    await db.refresh(silent)
    assert happened == ["stale_turn_minutes"]
    assert {key: getattr(silent, key) for key in committed if key != "updated_at"} == {
        key: value for key, value in committed.items() if key != "updated_at"}
    assert silent.status_reason is None and silent.stop_state is None
    assert await db.scalar(select(func.count()).select_from(AuditLog).where(
        AuditLog.action == "device.job.turn_stalled")) == 0


@pytest.mark.asyncio
async def test_a_question_to_the_owner_asked_during_the_check_keeps_the_turn(db, silent, monkeypatch):
    async def ask():
        db.add(DeviceJobApproval(request_id="r1", job_id=silent.id, owner_user_id=silent.owner_user_id, tool="Bash",
                                 expires_at=utc_now() + timedelta(minutes=5)))
        await db.flush()

    _during_the_check(monkeypatch, ask)
    assert await fail_stalled_turns(db, device_id=silent.device_id) == []
    await db.refresh(silent)
    assert (silent.status, silent.turn_state) == ("running", "accepted")


@pytest.mark.asyncio
async def test_a_turn_still_silent_under_the_lock_ends_as_stalled(db, silent):
    assert await fail_stalled_turns(db, device_id=silent.device_id) == [silent]
    assert (silent.status, silent.turn_state, silent.status_reason, silent.stop_state) == (
        "idle", "failed", "turn_stalled", "pending")
    assert await fail_stalled_turns(db, device_id=silent.device_id) == []
