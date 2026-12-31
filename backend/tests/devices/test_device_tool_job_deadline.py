"""A tool job's time runs from its creation while it waits and from its delivery once a device has it."""

from __future__ import annotations

from datetime import timedelta

import pytest
from sqlalchemy import update

from app.models import DeviceToolJob
from app.services.devices import tool_jobs, tree_archive
from app.time_utils import utc_now
from tests.conftest import shared_test_session_factory
from tests.devices.device_support import device_with_grant, user_named

pytestmark = pytest.mark.asyncio

STEPS = [{"id": "secrets", "tool": "gitleaks", "args": ["{archive:files}"]}]
ANSWER = {"steps": [{"id": "secrets", "status": "ok", "exit": 0}]}


class _Connection:
    def __init__(self, device_id: str) -> None:
        self.device_id, self.tools, self.sent = device_id, {"gitleaks": "8.30.1"}, []

    async def send(self, message_type: str, body: dict) -> None:
        self.sent.append((message_type, body))


async def _job(db, device_id: str, *, timeout: int = 600) -> DeviceToolJob:
    archive = tree_archive.build_archive([("a.py", b"KEY = 1\n")], name="files")
    return await tool_jobs.offer(db, purpose="check_proof", candidates=[device_id], archives=[archive], steps=STEPS,
                                 timeout_seconds=timeout)


async def _device(db):
    return (await device_with_grant(db, await user_named(db, "tool-owner")))[0]


@pytest.fixture(autouse=True)
def _archives(tmp_path, monkeypatch):
    monkeypatch.setenv("OCTRYX_DEVICE_ARCHIVE_DIR", str(tmp_path))


async def test_a_job_sent_late_keeps_the_devices_full_time_and_its_answer(db):
    device = await _device(db)
    job, connection = await _job(db, device.id), _Connection(device.id)
    job.created_at = utc_now() - timedelta(seconds=590)
    assert await tool_jobs.deliver(db, connection) == 1
    assert connection.sent[0][1]["timeout"] == 600
    await db.refresh(job)
    job.created_at -= timedelta(seconds=300)
    job.sent_at -= timedelta(seconds=300)
    await db.flush()
    assert await tool_jobs.expire(db) == 0 and await tool_jobs.result(db, job.id) is None
    assert await tool_jobs.apply_message(db, device.id, "tool_job_result", {"job_id": job.id, **ANSWER})
    assert (await tool_jobs.result(db, job.id))["state"] == "done"


async def test_a_sent_job_ends_after_its_own_time_and_a_later_answer_changes_nothing(db):
    device = await _device(db)
    job, connection = await _job(db, device.id), _Connection(device.id)
    await tool_jobs.deliver(db, connection)
    await db.refresh(job)
    job.sent_at -= timedelta(seconds=601)
    await db.flush()
    assert await tool_jobs.expire(db) == 1
    assert not await tool_jobs.apply_message(db, device.id, "tool_job_result", {"job_id": job.id, **ANSWER})
    ended = await tool_jobs.result(db, job.id)
    assert (ended["state"], ended["reason"]) == ("timeout", "the device did not answer in time")


async def test_an_overdue_job_ends_behind_a_page_of_jobs_that_still_have_time(db):
    for _ in range(tool_jobs.PAGE):
        await _job(db, "absent", timeout=3600)
    overdue = await _job(db, "absent", timeout=10)
    await db.execute(update(DeviceToolJob).values(created_at=utc_now() - timedelta(minutes=2)))
    await db.execute(update(DeviceToolJob).where(DeviceToolJob.id == overdue.id).values(
        created_at=utc_now() - timedelta(minutes=1)))
    assert await tool_jobs.expire(db) == 1
    await db.refresh(overdue)
    assert overdue.state == "timeout"


@pytest.mark.committed_db
async def test_an_expiry_that_read_the_job_before_its_delivery_never_ends_the_delivered_job(db):
    device = await _device(db)
    job = await _job(db, device.id)
    await db.commit()
    async with shared_test_session_factory() as other:
        await other.execute(update(DeviceToolJob).where(DeviceToolJob.id == job.id).values(
            state="sent", device_id=device.id, sent_at=utc_now(), created_at=utc_now() - timedelta(seconds=601)))
        await other.commit()
    assert job.state == "pending"  # what this session still remembers
    assert await tool_jobs._finish(db, job, "timeout", reason="stale") is False
    assert await tool_jobs.expire(db) == 0
    await db.refresh(job)
    assert (job.state, job.result) == ("sent", None)
