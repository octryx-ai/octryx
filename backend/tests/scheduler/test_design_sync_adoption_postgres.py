"""Adoption of older sync schedules against competing transactions on a real PostgreSQL server."""

# Every competitor is a separate connection whose transaction is really open; blocking is read from PostgreSQL.

from __future__ import annotations

import asyncio

from sqlalchemy import select

from app.models import Task, TaskStep
from app.services.admin.task.task_authoring import delete_task, update_task
from app.services.admin.task.task_structure import create_task_step, update_task_step
from app.services.design_sync_schedule.schedule_adoption import adopt_sync_schedule_capability
from tests.alembic_model_parity_support import requires_postgres
from tests.scheduler.design_sync_adoption_support import (
    DECLARED,
    WAIT_SECONDS,
    claimed,
    hold_commit,
    open_edit,
    queued_run,
    requeue,
    run_step,
    seed_legacy,
    stored_config,
    wait_blocked,
)
from tests.scheduler.scheduler_coordination_postgres_support import _scenario_test

pytestmark = requires_postgres


async def _declare_read_only(db, task_id):
    task = await db.get(Task, task_id)
    task.config = {**task.config, DECLARED: "read_only"}
    await db.commit()


async def _change_second_step(db, task_id):
    step_id = await db.scalar(select(TaskStep.id).where(TaskStep.task_id == task_id, TaskStep.position == 2))
    await update_task_step(db, task_id=task_id, step_id=step_id, payload={"instructions": "Changed by an admin."})


async def _refused_after_waiting(maker, edit) -> str:
    # The step starts while the edit is uncommitted, waits for it, and then judges what it committed.
    task_id = await seed_legacy(maker)
    async with open_edit(maker, lambda db: edit(db, task_id)) as finish:
        step = asyncio.create_task(run_step(maker, task_id))
        await wait_blocked(maker)
        assert not step.done()
        await finish()
        assert await asyncio.wait_for(step, WAIT_SECONDS) == "read_only"
    return task_id


async def _uncommitted_task_edits_win(maker):
    task_id = await _refused_after_waiting(maker, _declare_read_only)
    assert (await stored_config(maker, task_id))[DECLARED] == "read_only"

    task_id = await _refused_after_waiting(
        maker, lambda db, key: update_task(db, task_id=key, payload={"max_concurrent_agents": 2}))
    assert DECLARED not in await stored_config(maker, task_id)

    task_id = await _refused_after_waiting(
        maker, lambda db, key: create_task_step(db, task_id=key, payload={"name": "Extra"}))
    assert DECLARED not in await stored_config(maker, task_id)


test_uncommitted_task_edits_win = _scenario_test(_uncommitted_task_edits_win)


async def _uncommitted_step_edit_is_refused(maker):
    task_id = await seed_legacy(maker)
    async with open_edit(maker, lambda db: _change_second_step(db, task_id)) as finish:
        # Finishes while the edit is still open: it neither waits for the step nor adopts past it.
        assert await asyncio.wait_for(run_step(maker, task_id), WAIT_SECONDS) == "read_only"
        assert DECLARED not in await stored_config(maker, task_id)
        await finish()
    assert await run_step(maker, task_id) == "read_only"
    assert DECLARED not in await stored_config(maker, task_id)


test_uncommitted_step_edit_is_refused = _scenario_test(_uncommitted_step_edit_is_refused)


async def _abandoned_step_edit_delays_adoption(maker):
    task_id = await seed_legacy(maker)
    async with maker() as editor:
        step = await editor.scalar(select(TaskStep).where(TaskStep.task_id == task_id, TaskStep.position == 2))
        step.instructions = "Never saved."
        await editor.flush()
        assert await asyncio.wait_for(run_step(maker, task_id), WAIT_SECONDS) == "read_only"
        await editor.rollback()
    assert await run_step(maker, task_id) == "change"


test_abandoned_step_edit_delays_adoption = _scenario_test(_abandoned_step_edit_delays_adoption)


async def _adopt(maker, task_id) -> tuple[bool, str | None]:
    async with maker() as db:
        task = await db.get(Task, task_id)
        await db.commit()
        return await adopt_sync_schedule_capability(db, task, {}), task.config.get(DECLARED)


async def _two_processes_adopt_once(maker):
    task_id = await seed_legacy(maker)
    before = await stored_config(maker, task_id)
    async with maker() as gate:
        await gate.execute(select(Task.id).where(Task.id == task_id).with_for_update())
        both = [asyncio.create_task(_adopt(maker, task_id)) for _ in range(2)]
        await wait_blocked(maker, 2)
        await gate.rollback()
    outcomes = await asyncio.wait_for(asyncio.gather(*both), WAIT_SECONDS)
    assert sorted(outcomes) == [(False, "change"), (True, "change")]
    assert await stored_config(maker, task_id) == {**before, DECLARED: "change"}


test_two_processes_adopt_once = _scenario_test(_two_processes_adopt_once)


async def _edit_during_adoption(maker, change) -> dict:
    # The admin loaded the task before the adoption and saves while the adoption is uncommitted.
    task_id = await seed_legacy(maker)
    async with maker() as admin, maker() as db:
        loaded = await admin.get(Task, task_id)
        await admin.commit()
        task = await db.get(Task, task_id)
        await db.commit()
        written, release = hold_commit(db)
        adoption = asyncio.create_task(adopt_sync_schedule_capability(db, task, {}))
        await asyncio.wait_for(written.wait(), WAIT_SECONDS)
        change(loaded)
        saving = asyncio.create_task(admin.commit())
        await wait_blocked(maker)
        release.set()
        assert await asyncio.wait_for(adoption, WAIT_SECONDS) is True
        await asyncio.wait_for(saving, WAIT_SECONDS)
    return await stored_config(maker, task_id)


async def _edits_that_wait_for_the_adoption(maker):
    def restrict(task):
        task.config = {**task.config, DECLARED: "read_only"}

    def rename(task):
        task.name = "Renamed"

    assert (await _edit_during_adoption(maker, restrict))[DECLARED] == "read_only"
    assert (await _edit_during_adoption(maker, rename))[DECLARED] == "change"


test_edits_that_wait_for_the_adoption = _scenario_test(_edits_that_wait_for_the_adoption)


async def _replaced_process_does_not_adopt(maker):
    task_id = await seed_legacy(maker)
    before = await stored_config(maker, task_id)
    old = await claimed(maker, await queued_run(maker, task_id))
    async with maker() as recovery:
        await requeue(recovery, old)
        step = asyncio.create_task(run_step(maker, task_id, claim=old))
        await wait_blocked(maker)
        await recovery.commit()
    assert await asyncio.wait_for(step, WAIT_SECONDS) == "read_only"
    assert await stored_config(maker, task_id) == before

    new = await claimed(maker, old.run_id)
    assert new.generation == old.generation + 1
    assert await run_step(maker, task_id, claim=new) == "change"


test_replaced_process_does_not_adopt = _scenario_test(_replaced_process_does_not_adopt)


async def _deletion_does_not_deadlock(maker):
    task_id = await seed_legacy(maker)
    async with open_edit(maker, lambda db: delete_task(db, task_id=task_id)) as finish:
        adoption = asyncio.create_task(_adopt(maker, task_id))
        await wait_blocked(maker)
        await finish()
        assert (await asyncio.wait_for(adoption, WAIT_SECONDS))[0] is False
    async with maker() as db:
        assert await db.get(Task, task_id) is None

    # The other way round: the deletion holds the steps and still needs the task the adoption waits for or holds.
    task_id = await seed_legacy(maker)
    async with maker() as deleting:
        await deleting.execute(select(TaskStep.id).where(TaskStep.task_id == task_id).with_for_update())
        assert await asyncio.wait_for(_adopt(maker, task_id), WAIT_SECONDS) == (False, None)
        await asyncio.wait_for(delete_task(deleting, task_id=task_id), WAIT_SECONDS)


test_deletion_does_not_deadlock = _scenario_test(_deletion_does_not_deadlock)
