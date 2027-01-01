"""Devices that left without a goodbye (an API crash) are found by the periodic sweep, with no route and no channel."""

from __future__ import annotations

import asyncio
from datetime import timedelta

import pytest
from sqlalchemy import select

from app.models import DeviceJobApproval
from app.services.devices import job_sweep
from app.services.devices.hub import device_hub
from app.services.devices.jobs import start_turn
from app.services.devices.jobs_channel import DeviceJobHandlers
from app.services.workflow_runs import sweep as run_sweep
from app.time_utils import utc_now
from tests.conftest import shared_test_session_factory
from tests.devices.device_support import RecordingConnection, chat_session, device_with_grant, user_named

pytestmark = pytest.mark.asyncio


@pytest.fixture(autouse=True)
def _hub():
    device_hub.clear()
    yield
    device_hub.clear()


async def _running(db, name: str = "Mac", *, seen: timedelta = timedelta(minutes=10)):
    user = await user_named(db, "sweep-owner")
    device, _ = await device_with_grant(db, user, name=name)
    device.last_seen_at = utc_now() - seen
    session = await chat_session(db, user)
    job = await start_turn(db, owner_user_id=user.id, device=device, session_id=session.id,
                           workspace_id=session.project_id, folder="/home/sample/src", profile="governed", prompt="Go")
    job.status, job.turn_state = "running", "accepted"
    await db.commit()
    return device, job


async def _question(db, job, *, due: timedelta) -> DeviceJobApproval:
    approval = DeviceJobApproval(request_id="r1", job_id=job.id, owner_user_id=job.owner_user_id, tool="Bash",
                                 expires_at=utc_now() + due)
    db.add(approval)
    await db.commit()
    return approval


async def test_a_crashed_connection_gets_its_grace_time_and_then_its_turn_is_lost(db):
    _device, job = await _running(db)
    approval = await _question(db, job, due=timedelta(minutes=-1))
    assert await job_sweep.sweep_silent_devices(db) == 0
    assert approval.status == "expired"
    assert job.status == "running" and job.disconnected_at is not None  # it may still come back
    noticed = job.disconnected_at
    assert await job_sweep.sweep_silent_devices(db) == 0 and job.disconnected_at == noticed

    job.disconnected_at = utc_now() - timedelta(minutes=6)
    await db.commit()
    assert await job_sweep.sweep_silent_devices(db) == 1
    assert (job.status, job.status_reason, job.stop_state) == ("device_lost", "device_offline", "pending")
    assert await job_sweep.sweep_silent_devices(db) == 0


async def test_approvals_expire_before_the_turn_is_lost(db, monkeypatch):
    _device, job = await _running(db)
    approval = await _question(db, job, due=timedelta(minutes=-1))
    job.disconnected_at = utc_now() - timedelta(minutes=6)
    await db.commit()
    seen, lose = [], job_sweep.mark_lost_jobs

    async def recorded(session, **scope):
        seen.append((await session.execute(select(DeviceJobApproval.status).where(
            DeviceJobApproval.id == approval.id))).scalar_one())
        return await lose(session, **scope)

    monkeypatch.setattr(job_sweep, "mark_lost_jobs", recorded)
    assert await job_sweep.sweep_silent_devices(db) == 1
    assert seen == ["expired"]


async def test_an_overdue_question_of_an_ended_turn_expires_too(db):
    _device, job = await _running(db)
    approval = await _question(db, job, due=timedelta(minutes=-1))
    job.status = "device_lost"
    await db.commit()
    await job_sweep.sweep_silent_devices(db)
    assert approval.status == "expired"


@pytest.mark.parametrize("here", [True, False], ids=["connected-here", "connected-to-another-process"])
async def test_a_connected_device_is_left_to_its_channel(db, here):
    device, job = await _running(db, seen=timedelta(minutes=10) if here else timedelta(seconds=20))
    if here:
        await device_hub.attach(RecordingConnection(device.id))
    approval = await _question(db, job, due=timedelta(minutes=-1))
    assert await job_sweep.sweep_silent_devices(db) == 0
    assert job.disconnected_at is None and approval.status == "pending"


async def test_a_reconnect_within_the_grace_time_keeps_the_turn(db):
    device, job = await _running(db)
    await job_sweep.sweep_silent_devices(db)
    device.last_seen_at = utc_now()
    await DeviceJobHandlers().welcome_streams(db, device)
    await db.commit()
    assert await job_sweep.sweep_silent_devices(db) == 0
    assert job.status == "running" and job.disconnected_at is None


async def test_one_failing_device_does_not_hold_back_the_others(db, monkeypatch):
    jobs = [(await _running(db, name))[1] for name in ("One", "Two")]
    for job in jobs:
        job.disconnected_at = utc_now() - timedelta(minutes=6)
    await db.commit()
    first = min(jobs, key=lambda job: job.device_id)
    second = max(jobs, key=lambda job: job.device_id)
    failing, lose = first.device_id, job_sweep.mark_lost_jobs

    async def sometimes(session, *, device_id):
        if device_id == failing:
            raise RuntimeError("boom")
        return await lose(session, device_id=device_id)

    monkeypatch.setattr(job_sweep, "mark_lost_jobs", sometimes)
    assert await job_sweep.sweep_silent_devices(db) == 1
    for job in jobs:
        await db.refresh(job)
    assert (first.status, second.status) == ("running", "device_lost")


@pytest.mark.committed_db
async def test_the_workflow_sweep_worker_finds_the_lost_turn_after_devices_could_reconnect(db, monkeypatch):
    _device, job = await _running(db)
    job.disconnected_at = utc_now() - timedelta(minutes=6)
    await db.commit()
    rounds, swept = [], asyncio.Event()

    async def runs(_db):
        rounds.append("runs")

    async def devices(session):
        rounds.append("devices")
        await sweep(session)
        swept.set()

    sweep = job_sweep.sweep_silent_devices
    monkeypatch.setattr(run_sweep, "sweep_waiting_runs", runs)
    monkeypatch.setattr(job_sweep, "sweep_silent_devices", devices)

    async def purge_transcripts(_db):
        rounds.append("transcripts")
        raise RuntimeError("a failed purge never ends the loop")

    worker = run_sweep.WorkflowRunSweepWorker(shared_test_session_factory, purge_transcripts=purge_transcripts,
                                              interval_seconds=0.05)
    await worker.start()
    try:
        await asyncio.wait_for(swept.wait(), 20)
    finally:
        await worker.stop()
    await db.refresh(job)
    assert rounds[:3] == ["runs", "transcripts", "devices"] and job.status == "device_lost"
