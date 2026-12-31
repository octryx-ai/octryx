"""A board wake starts one coordinator turn, and only while the run, its binding and its owner still allow it."""

from __future__ import annotations

import pytest
from sqlalchemy import select, update

from app.models import SafeModeState, Session, User, WorkflowRunEvent
from app.services.workflow_runs.runtime_target import adapter
from app.services.workflow_runs.teamwork import coordinator
from tests.scripted_pool_support import scripted_pool  # noqa: F401 - fixture
from tests.test_teamwork_board import _ask, _finish, _hub, _split  # noqa: F401 - autouse fixture
from tests.test_workflow_run_turn_offers import _replay, published  # noqa: F401 - fixture

pytestmark = [pytest.mark.usefixtures("scripted_pool"), pytest.mark.asyncio]


async def _free(db):
    admin, device, thread, run, job, to_hash = await _split(db)
    await _finish(db, job)
    return admin, device, thread, run, job, to_hash


async def _refusals(db, run):
    rows = (await db.execute(select(WorkflowRunEvent).where(
        WorkflowRunEvent.run_id == run.id, WorkflowRunEvent.kind == coordinator.EVENT_WAKE_REFUSED))).scalars()
    return [row.detail["reason"] for row in rows]


async def test_an_owner_deactivated_since_the_run_started_gets_no_turn(db):
    admin, _device, _thread, run, job, to_hash = await _free(db)
    turns = job.turn_count
    # Another transaction's change: the loaded user object still says active.
    await db.execute(update(User).where(User.id == admin.id).values(is_active=False)
                     .execution_options(synchronize_session=False))
    question = await _ask(db, run, admin, to_hash)
    assert job.turn_count == turns
    assert run.context[coordinator.WAKE_KEY]["pending"] == [question.id]
    assert await _refusals(db, run) == ["inactive_identity"]


async def test_a_thread_moved_to_another_workspace_gets_no_turn(db):
    admin, _device, thread, run, job, to_hash = await _free(db)
    turns = job.turn_count
    await db.execute(update(Session).where(Session.id == thread.id).values(project_id=None)
                     .execution_options(synchronize_session=False))
    await _ask(db, run, admin, to_hash)
    assert job.turn_count == turns and await _refusals(db, run) == ["project_not_found"]


@pytest.mark.parametrize("change", [{"folder": "/home/sample/src/other"}, {"device_id": "another"},
                                    {"kind": "terminal"}])
async def test_a_thread_that_left_the_runs_target_gets_no_turn(db, change):
    admin, _device, thread, run, job, to_hash = await _free(db)
    turns = job.turn_count
    run.context = {**run.context, "runtime_target": {**thread.metadata_["execution_target"], **change}}
    question = await _ask(db, run, admin, to_hash)
    assert job.turn_count == turns and await _refusals(db, run) == ["runtime_target_mismatch"]
    assert run.context[coordinator.WAKE_KEY]["pending"] == [question.id]


async def test_an_emergency_stop_holds_the_wake_until_it_is_lifted(db):
    admin, _device, _thread, run, job, to_hash = await _free(db)
    turns = job.turn_count
    hold = SafeModeState(project_id=run.project_id, state="active", reason="incident", block_new_runs=True)
    db.add(hold)
    await db.flush()
    question = await _ask(db, run, admin, to_hash)
    assert job.turn_count == turns and await _refusals(db, run) == ["emergency_stop"]
    await db.delete(hold)
    await db.flush()
    assert await coordinator.start_pending_wake(db, run) == job.id
    assert job.turn_count == turns + 1 and question.id in job.turn_prompt


async def test_a_paused_run_keeps_the_messages_and_starts_nothing(db):
    admin, _device, _thread, run, job, to_hash = await _split(db)
    question = await _ask(db, run, admin, to_hash)
    run.status = "paused"
    await _finish(db, job)
    assert job.turn_count == 1
    assert run.context[coordinator.WAKE_KEY]["pending"] == [question.id]


async def test_a_start_that_breaks_after_its_job_was_made_leaves_no_turn_behind(db, monkeypatch):
    admin, _device, _thread, run, job, to_hash = await _free(db)
    turns = job.turn_count

    async def broken(*_args):
        raise ValueError("runtime returned an unbound workflow job")

    with monkeypatch.context() as patch:
        patch.setattr(adapter, "is_pool_runner", broken)
        question = await _ask(db, run, admin, to_hash)
    await db.refresh(job)
    assert (job.turn_count, job.status) == (turns, "idle")
    assert run.context[coordinator.WAKE_KEY]["pending"] == [question.id]
    assert await coordinator.start_pending_wake(db, run) == job.id
    assert job.turn_count == turns + 1


async def test_a_replayed_post_never_starts_a_second_turn_when_the_wake_state_was_lost(db):
    admin, _device, _thread, run, job, to_hash = await _free(db)
    question = await _ask(db, run, admin, to_hash)
    await _finish(db, job)
    turns = job.turn_count
    run.context = {key: value for key, value in run.context.items() if key != coordinator.WAKE_KEY}
    await db.flush()
    assert await coordinator.board_posted(db, question) is None
    assert job.turn_count == turns
    wake = run.context[coordinator.WAKE_KEY]
    assert (wake["pending"], wake["woken"]) == ([], [question.id])
    later = await _ask(db, run, admin, to_hash, body="And the test id?")
    assert job.turn_count == turns + 1 and later.id in job.turn_prompt and question.id not in job.turn_prompt


async def test_a_coordinator_wake_is_replayable_only_after_the_outer_commit(db, published):  # noqa: F811
    import asyncio

    admin, _device, thread, run, job, to_hash = await _free(db)
    await db.commit()
    await asyncio.sleep(0)
    published.clear()
    await _ask(db, run, admin, to_hash)
    await asyncio.sleep(0)
    assert not published
    await db.commit()
    await asyncio.sleep(0)
    [(session_id, live)] = published
    assert session_id == thread.id
    assert live["job"]["turn_id"] == job.turn_id
    replay = await _replay(db, session_id, "0")
    assert [event["eventId"] for event in replay if event["job"]["turn_id"] == job.turn_id] == [live["eventId"]]
    assert await _replay(db, session_id, live["cursor"]) == []
