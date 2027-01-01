"""A teamwork item's turn, first or follow-up, is a durable offer: stored with its start, published only after the commit,
replayed to a reconnecting chat, and never recorded for a start that was refused, repeated or rolled back."""

from __future__ import annotations

import asyncio

import pytest

from app.models import DeviceJob
from app.services.workflow_runs.teamwork import device_work_state
from app.services.workflow_runs.teamwork.device_items import DeviceExecutor, _remember_sequential_session
from tests.scripted_pool_support import scripted_pool  # noqa: F401 - fixture
from tests.teamwork_device_support import (  # noqa: F401 - the device-run harness and its fixtures
    BRANCH,
    FOLDER,
    ITEMS,
    _hub,
    _jobs,
    _run,
    admitted,
)
from tests.test_workflow_run_turn_offers import _offers, _replay, published  # noqa: F401 - fixture

pytestmark = [pytest.mark.asyncio, pytest.mark.usefixtures("scripted_pool", "admitted")]
both_modes = pytest.mark.parametrize("sequential", ["", device_work_state.FALLBACK_NOT_PARALLEL],
                                     ids=["own_thread", "sequential"])


async def _ready(db, published):  # noqa: F811
    admin, _device, thread, run = await _run(db)
    run.context = {**run.context, device_work_state.GIT_KEY: {"seq": 1, "branched": {
        "api": {"folder": f"{FOLDER}/.octryx-items/api", "branch": f"{BRANCH}--api", "head": "b" * 40}}}}
    await db.commit()
    await asyncio.sleep(0)
    published.clear()  # the harness starts the run with a turn of its own
    return admin, thread, run


async def _start(db, run, sequential: str, **fields) -> dict:
    return await DeviceExecutor(slots=4, sequential=sequential).start(db, run, {**ITEMS["api"], **fields})


async def _committed(db) -> None:
    await db.commit()
    await asyncio.sleep(0)


def _turns(published) -> list[tuple[str, str]]:  # noqa: F811
    return [(payload["job"]["id"], payload["job"]["turn_id"]) for _session, payload in published]


@both_modes
async def test_the_first_and_the_follow_up_turn_are_published_after_commit_and_replayed(db, published, sequential):  # noqa: F811
    _admin, _thread, run = await _ready(db, published)
    cursor, turns = "0", []
    for iteration in (1, 2):
        started = await _start(db, run, sequential, iteration=iteration)
        assert started["status"] == "running"
        job = await db.get(DeviceJob, started["job_id"])
        await asyncio.sleep(0)
        assert _turns(published) == turns  # nothing is said before the commit
        await _committed(db)
        turns.append((job.id, job.turn_id))
        assert _turns(published) == turns

        # A chat that was away reads the same event from its cursor, once.
        session_id, live = published[-1]
        assert session_id == started["session_id"] == job.session_id
        replayed = [offer for offer in await _replay(db, session_id, cursor) if offer["job"]["turn_id"] == job.turn_id]
        assert [(offer["cursor"], offer["eventId"]) for offer in replayed] == [(live["cursor"], live["eventId"])]
        cursor = live["cursor"]
        assert await _replay(db, session_id, cursor) == []

        job.claude_session_id, job.status, job.turn_state = "engine-session", "idle", "finished"
        if sequential:
            await _remember_sequential_session(db, run, "api", job)
    assert turns[0][1] != turns[1][1]
    assert job.resume_claude_session_id == "engine-session"  # the follow-up continued the item's own session


@both_modes
async def test_a_repeated_start_adds_neither_a_job_nor_an_offer(db, published, sequential):  # noqa: F811
    _admin, _thread, run = await _ready(db, published)
    started = await _start(db, run, sequential)
    await _committed(db)
    jobs, offers = await _jobs(db, started["session_id"]), await _offers(db, started["session_id"])
    await _start(db, run, sequential)
    await _committed(db)
    assert len(await _jobs(db, started["session_id"])) == len(jobs)
    assert len(await _offers(db, started["session_id"])) == len(offers)
    assert len(published) == 1


@both_modes
async def test_a_rolled_back_start_is_never_published(db, published, sequential):  # noqa: F811
    _admin, _thread, run = await _ready(db, published)
    with pytest.raises(ValueError, match="undone"):
        async with db.begin_nested():
            started = await _start(db, run, sequential)
            assert started["status"] == "running"
            turn_id = (await db.get(DeviceJob, started["job_id"])).turn_id
            assert turn_id in [row.details["turn_id"] for row in await _offers(db, started["session_id"])]
            raise ValueError("undone")
    await _committed(db)
    assert published == []
    assert turn_id not in [row.details["turn_id"] for row in await _offers(db, started["session_id"])]


@both_modes
async def test_an_owner_without_workspace_access_gets_no_job_and_no_offer(db, published, sequential):  # noqa: F811
    admin, thread, run = await _ready(db, published)
    admin.is_active = False
    await db.flush()
    before = [(job.id, job.turn_id) for job in await _jobs(db, thread.id)]
    known = len(await _offers(db, thread.id))
    refused = await _start(db, run, sequential)
    await _committed(db)
    assert refused["status"] == "pending" and "inactive_identity" in refused["refused"]
    assert published == [] and len(await _offers(db, thread.id)) == known
    assert [(job.id, job.turn_id) for job in await _jobs(db, thread.id)] == before
    if refused.get("session_id"):
        assert await _jobs(db, refused["session_id"]) == [] and await _offers(db, refused["session_id"]) == []
