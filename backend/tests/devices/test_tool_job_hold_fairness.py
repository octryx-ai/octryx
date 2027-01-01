"""Jobs an emergency stop holds do not use up a device's delivery pass: later jobs of other Workspaces are still sent,
oldest first, only to their candidates and with bounded work."""

from __future__ import annotations

from datetime import timedelta

import pytest

from app.models import DeviceToolJob
from app.services.devices import tool_jobs
from app.time_utils import utc_now
from tests.devices.test_emergency_stop_tool_jobs import _Connection, _setup, _stop, _workspace

pytestmark = pytest.mark.asyncio


async def _queue(db, device_id, workspace_id, count, *, age, **changes):
    # ``count`` pending jobs, one millisecond apart, the first one ``age`` seconds old.
    start = utc_now() - timedelta(seconds=age)
    jobs = [DeviceToolJob(**{"purpose": "check_proof", "candidates": [device_id], "needs": ["gitleaks"], "steps": [],
                             "archives": [], "workspace_id": workspace_id, "timeout_seconds": 600,
                             "created_at": start + timedelta(milliseconds=index), **changes})
            for index in range(count)]
    db.add_all(jobs)
    await db.flush()
    return [job.id for job in jobs]


def _sent(connection):
    return [body["job_id"] for _kind, body in connection.sent]


async def test_held_jobs_do_not_starve_later_jobs_of_another_workspace(db):
    _user, device, stopped = await _setup(db)
    running = await _workspace(db)
    held = await _queue(db, device.id, stopped.id, 60, age=300)
    free = await _queue(db, device.id, running.id, 3, age=100)
    state = await _stop(db, stopped.id)
    connection = _Connection(device.id)
    assert await tool_jobs.deliver(db, connection) == 3
    assert _sent(connection) == free
    state.state = "off"
    await db.flush()
    resumed = _Connection(device.id)
    assert await tool_jobs.deliver(db, resumed) == 50
    assert _sent(resumed) == held[:50]


async def test_other_devices_jobs_and_missing_tools_do_not_starve_a_device(db):
    _user, device, project = await _setup(db)
    await _queue(db, "elsewhere", project.id, 60, age=300)
    await _queue(db, device.id, project.id, 60, age=200, needs=["ast-grep"])
    own = await _queue(db, device.id, project.id, 2, age=100)
    connection = _Connection(device.id)
    assert await tool_jobs.deliver(db, connection) == 2
    assert _sent(connection) == own


async def test_a_pass_asks_once_per_held_workspace_and_stops_at_its_page_limit(db, monkeypatch):
    _user, device, stopped = await _setup(db)
    running = await _workspace(db)
    await _queue(db, device.id, stopped.id, 60, age=300)
    await _stop(db, stopped.id)
    asked, real = [], tool_jobs.tool_job_held

    async def counted(db_, **scope):
        asked.append(scope["workspace_id"])
        return await real(db_, **scope)

    monkeypatch.setattr(tool_jobs, "tool_job_held", counted)
    assert await tool_jobs.deliver(db, _Connection(device.id)) == 0
    assert asked == [stopped.id]
    monkeypatch.setattr(tool_jobs, "MAX_PAGES", 2)
    await _queue(db, device.id, running.id, 100, age=200, needs=["ast-grep"])
    await _queue(db, device.id, running.id, 1, age=100)
    assert await tool_jobs.deliver(db, _Connection(device.id)) == 0
