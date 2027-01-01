"""A WIP push that is cancelled, lost or replayed: one commit on the remote, and no database connection held meanwhile."""

from __future__ import annotations

import asyncio
import os
from pathlib import Path

import pytest
from sqlalchemy import select, update

from app.models import DeviceJob, DeviceJobEvent, WorkflowRun, WorkflowRunEvent
from app.services.devices.channel_protocol import RESULT_DUPLICATE, RESULT_STORED
from app.services.devices.hub import device_hub
from app.services.devices.jobs_channel import DeviceJobHandlers
from app.services.workflow_runs import server_wip
from app.services.workflow_runs.workspace import origin_auth
from tests.devices.device_support import RecordingConnection
from tests.scripted_pool_support import scripted_pool  # noqa: F401 - fixture
from tests.test_workflow_run_wip import PATCH_V2, _git, _repos
from tests.workflow_run_octryx_continuation_support import _confirm, _device_run, _jobs

pytestmark = pytest.mark.usefixtures("scripted_pool")


@pytest.fixture(autouse=True)
def _hub():
    device_hub.clear()
    yield
    device_hub.clear()


def _commits(remote: Path, base: str, run_id: str) -> int:
    return int(_git(remote, "rev-list", "--count", f"{base}..octryx-wip/{run_id}"))


async def _cancel_in_hook(push, started: Path) -> None:
    # Observe the actual hook and its exit instead of relying on the scheduler winning a one-second race.
    try:
        async with asyncio.timeout(60):
            while not started.exists() or not started.read_text().strip():
                if push.done():
                    pytest.fail(f"Push ended before the hook ran: {await push}")
                await asyncio.sleep(0.02)
        pid = int(started.read_text())
    finally:
        if not push.done():
            push.cancel()
            with pytest.raises(asyncio.CancelledError):
                await push
    async with asyncio.timeout(10):
        while True:
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                return
            await asyncio.sleep(0.02)


@pytest.mark.asyncio
async def test_a_cancelled_push_leaves_no_git_running_and_its_replay_writes_once(tmp_path, monkeypatch):
    remote, server, base = _repos(tmp_path, monkeypatch)
    started, finished = tmp_path / "started", tmp_path / "finished"
    hook = remote / "hooks" / "pre-receive"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text(f"#!/bin/sh\necho $$ > '{started}'\nsleep 30\ntouch '{finished}'\n")
    hook.chmod(0o755)
    push = asyncio.create_task(server_wip.build_and_push(server, "run-1", base, PATCH_V2, None))
    await _cancel_in_hook(push, started)
    assert not finished.exists() and not _git(remote, "branch", "--list", "octryx-wip/run-1")

    hook.unlink()
    assert (await server_wip.build_and_push(server, "run-1", base, PATCH_V2, None))["state"] == "pushed"
    assert _commits(remote, base, "run-1") == 1


@pytest.mark.asyncio
async def test_a_push_refused_because_the_same_work_just_landed_is_saved(tmp_path, monkeypatch):
    remote, server, base = _repos(tmp_path, monkeypatch)
    git = server_wip.remote_git

    async def overtaken(root, command, *args, **kwargs):
        if command == "push":
            sha = args[-1].partition(":")[0]
            other = _git(server, "commit-tree", f"{sha}^{{tree}}", "-p", base, "-m", "the earlier attempt")
            _git(server, "push", "-q", "origin", f"{other}:refs/heads/octryx-wip/run-1")
        return await git(root, command, *args, **kwargs)

    monkeypatch.setattr(server_wip, "remote_git", overtaken)
    saved = await server_wip.build_and_push(server, "run-1", base, PATCH_V2, None)
    assert (saved["state"], saved.get("sha")) == ("unchanged", _git(remote, "rev-parse", "octryx-wip/run-1"))
    assert _commits(remote, base, "run-1") == 1


@pytest.mark.asyncio
async def test_a_push_nobody_can_check_is_unconfirmed_not_refused(tmp_path, monkeypatch):
    remote, server, base = _repos(tmp_path, monkeypatch)
    git, lost = server_wip.remote_git, []

    async def offline_after_push(root, command, *args, **kwargs):
        if lost:
            return 128, "", "connection lost"
        result = await git(root, command, *args, **kwargs)
        if command == "push":
            lost.append(command)
            return 128, "", "connection lost"
        return result

    monkeypatch.setattr(server_wip, "remote_git", offline_after_push)
    result = await server_wip.build_and_push(server, "run-1", base, PATCH_V2, None)
    assert (result["state"], result["reason"]) == ("failed", "push_unconfirmed")
    lost.clear()
    assert (await server_wip.build_and_push(server, "run-1", base, PATCH_V2, None))["state"] == "unchanged"
    assert _commits(remote, base, "run-1") == 1


async def _run_with_change(db, tmp_path, monkeypatch):
    async def _no_credential(_db, _run, _root):
        return None

    monkeypatch.setattr(origin_auth, "origin_git_env", _no_credential)
    remote, server, base = _repos(tmp_path, monkeypatch)
    admin, _device, thread, run = await _device_run(db)
    await _confirm(db, run, admin)
    [job] = await _jobs(db, thread)
    run.context = {**dict(run.context or {}), "local_path": str(server), "base_sha": base,
                   "device_change": {"base": base, "patch": PATCH_V2}}
    await db.commit()

    async def deliver(seq: int = 1):
        return await DeviceJobHandlers().stream_event(db, RecordingConnection(job.device_id), {
            "type": "job_event", "stream": job.id, "seq": seq,
            "body": {"turn_id": job.turn_id, "kind": "wip_failed", "reason": "push_refused"}})

    return remote, base, run, job, deliver


async def _saved_events(db, run) -> list[str]:
    return list((await db.execute(select(WorkflowRunEvent.kind).where(
        WorkflowRunEvent.run_id == run.id, WorkflowRunEvent.kind.like("wip_%")))).scalars())


@pytest.mark.asyncio
async def test_the_push_holds_no_transaction_and_keeps_what_the_run_gained_meanwhile(db, tmp_path, monkeypatch):
    _remote, _base, run, _job, deliver = await _run_with_change(db, tmp_path, monkeypatch)
    push, held = server_wip.build_and_push, []

    async def slow(*args):
        held.append(db.in_transaction())
        await db.execute(update(WorkflowRun).where(WorkflowRun.id == run.id).values(
            context={**run.context, "meanwhile": 1}).execution_options(synchronize_session=False))
        await db.commit()
        return await push(*args)

    monkeypatch.setattr(server_wip, "build_and_push", slow)
    assert await deliver() == RESULT_STORED
    await db.commit()
    await db.refresh(run)
    assert held == [False]
    assert run.context["meanwhile"] == 1 and run.context["wip"]["by"] == "server"
    assert await _saved_events(db, run) == ["wip_pushed"]


@pytest.mark.asyncio
async def test_an_event_another_connection_stored_during_the_push_is_not_recorded_twice(db, tmp_path, monkeypatch):
    _remote, _base, run, job, deliver = await _run_with_change(db, tmp_path, monkeypatch)
    push = server_wip.build_and_push

    async def overtaken(*args):
        await db.execute(update(DeviceJob).where(DeviceJob.id == job.id).values(last_event_seq=1)
                         .execution_options(synchronize_session=False))
        await db.commit()
        return await push(*args)

    monkeypatch.setattr(server_wip, "build_and_push", overtaken)
    assert await deliver() == RESULT_DUPLICATE
    assert await _saved_events(db, run) == []


@pytest.mark.asyncio
async def test_an_event_cancelled_after_its_push_is_replayed_without_a_second_write(db, tmp_path, monkeypatch):
    remote, base, run, job, deliver = await _run_with_change(db, tmp_path, monkeypatch)
    git = server_wip.remote_git

    async def cancelled(root, command, *args, **kwargs):
        result = await git(root, command, *args, **kwargs)
        if command == "push":
            raise asyncio.CancelledError
        return result

    monkeypatch.setattr(server_wip, "remote_git", cancelled)
    with pytest.raises(asyncio.CancelledError):
        await deliver()
    await db.rollback()
    await db.refresh(job)
    await db.refresh(run)
    assert not (await db.execute(select(DeviceJobEvent.id).where(DeviceJobEvent.job_id == job.id))).scalars().all()

    assert await deliver() == RESULT_STORED  # the replay never pushes: ``cancelled`` would raise again
    assert await deliver() == RESULT_DUPLICATE
    assert run.context["wip"]["sha"] == _git(remote, "rev-parse", f"octryx-wip/{run.id}")
    assert _commits(remote, base, run.id) == 1 and await _saved_events(db, run) == ["wip_pushed"]
