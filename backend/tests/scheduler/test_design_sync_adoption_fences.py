"""What the adoption re-reads once it holds its rows. Real lock contention is in the ``_postgres`` module."""

from __future__ import annotations

import pytest
from sqlalchemy import select

from app.models import Project, Task, TaskStep, User
from app.services.admin.task.task_authoring import delete_task, update_task
from app.services.admin.task.task_structure import create_task_step, update_task_step
from app.services.design_sync_schedule.schedule_adoption import adopt_sync_schedule_capability
from tests.alembic_model_parity_support import migrated_database
from tests.scheduler.design_sync_adoption_support import (
    DECLARED,
    claimed,
    open_edit,
    queued_run,
    requeue,
    run_step,
    seed_legacy,
    stored_config,
)
from tests.scheduler.scheduler_coordination_postgres_support import _run


@pytest.fixture(scope="module")
def database(tmp_path_factory):
    with migrated_database("sqlite", tmp_path_factory.mktemp("adoption")) as scratch:
        yield scratch


async def _adopt_while(maker, task_id, edit) -> bool:
    # ``edit`` is committed by another session after the first look at the task and before its lock.
    async def edited_meanwhile() -> bool:
        async with maker() as other:
            await edit(other, await other.get(Task, task_id))
            await other.commit()
        return True

    async with maker() as db:
        task = await db.get(Task, task_id)
        await db.commit()
        return await adopt_sync_schedule_capability(db, task, {}, holds_run=edited_meanwhile)


async def _restrict_workspace(db, task):
    (await db.get(Project, task.project_id)).config = {"tool_policy": {"mode": "read_only"}}


async def _change_owner(db, task):
    owner = User(username=f"new-{task.id[:8]}", email=f"{task.id[:8]}@example.invalid", password_hash="not-a-login")
    db.add(owner)
    await db.flush()
    task.owner_id = owner.id


async def _declare_read_only(db, task):
    task.config = {**task.config, DECLARED: "read_only"}


async def _add_step(db, task):
    db.add(TaskStep(task_id=task.id, position=3, name="Extra", step_type="analysis"))


async def _nothing(db, task):
    return None


@pytest.mark.parametrize("edit, adopted", [
    (_nothing, True), (_restrict_workspace, False), (_change_owner, False), (_declare_read_only, False),
    (_add_step, False),
])
def test_a_change_between_the_first_look_and_the_lock_decides(database, edit, adopted):
    async def scenario(maker):
        task_id = await seed_legacy(maker)
        assert await _adopt_while(maker, task_id, edit) is adopted
        assert ((await stored_config(maker, task_id)).get(DECLARED) == "change") is adopted

    _run(database.url, scenario)


async def _edit_step(db, task_id):
    step_id = await db.scalar(select(TaskStep.id).where(TaskStep.task_id == task_id, TaskStep.position == 2))
    await update_task_step(db, task_id=task_id, step_id=step_id, payload={"instructions": "Changed by an admin."})


@pytest.mark.parametrize("edit", [
    lambda db, key: update_task(db, task_id=key, payload={"max_concurrent_agents": 2}),
    lambda db, key: create_task_step(db, task_id=key, payload={"name": "Extra"}),
    _edit_step,
], ids=["task", "added step", "changed step"])
def test_an_edit_saved_through_the_admin_services_is_never_raised(database, edit):
    async def scenario(maker):
        task_id = await seed_legacy(maker)
        async with open_edit(maker, lambda db: edit(db, task_id)) as finish:
            await finish()
        assert await run_step(maker, task_id) == "read_only"
        assert DECLARED not in await stored_config(maker, task_id)

    _run(database.url, scenario)


def test_a_schedule_deleted_after_the_first_look_is_left_deleted(database):
    async def scenario(maker):
        task_id = await seed_legacy(maker)
        assert await _adopt_while(maker, task_id, lambda db, task: delete_task(db, task_id=task.id)) is False
        async with maker() as db:
            assert await db.get(Task, task_id) is None

    _run(database.url, scenario)


def test_a_superseded_attempt_does_not_adopt_and_its_replacement_does(database):
    async def scenario(maker):
        task_id = await seed_legacy(maker)
        before = await stored_config(maker, task_id)
        old = await claimed(maker, await queued_run(maker, task_id))
        async with maker() as recovery:
            await requeue(recovery, old)
            await recovery.commit()
        new = await claimed(maker, old.run_id)
        assert (old.generation, new.generation) == (1, 2)

        assert await run_step(maker, task_id, claim=old) == "read_only"
        assert await stored_config(maker, task_id) == before
        assert await run_step(maker, task_id, claim=new) == "change"
        assert await stored_config(maker, task_id) == {**before, DECLARED: "change"}

    _run(database.url, scenario)


def test_a_declared_schedule_restricted_after_the_run_loaded_it_runs_read_only(database):
    async def scenario(maker):
        task_id = await seed_legacy(maker)
        assert await run_step(maker, task_id) == "change"

        async def restrict():
            async with maker() as admin:
                await _declare_read_only(admin, await admin.get(Task, task_id))
                await admin.commit()

        assert await run_step(maker, task_id, loaded=restrict) == "read_only"
        assert (await stored_config(maker, task_id))[DECLARED] == "read_only"

    _run(database.url, scenario)
