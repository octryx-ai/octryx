"""Shared helpers for the sync schedule adoption tests: separate sessions on one migrated scratch database."""

from __future__ import annotations

import asyncio
import uuid
from contextlib import asynccontextmanager, nullcontext
from unittest.mock import patch

from sqlalchemy import select, text

from app.models import Project, Task, TaskQueueEntry, TaskRun, TaskStep, User
from app.scheduler.dispatch.claims import QueueClaim, claim_run
from app.scheduler.dispatch.completion import guard_progress
from app.scheduler.execution._step_connector_execution import execute_connector_action
from app.services.design_sync_schedule.schedule_definition import SYNC_TASK_FIELDS, sync_task_config, sync_task_steps

DECLARED = "capability_class"
WAIT_SECONDS = 20


async def seed_legacy(maker) -> str:
    # Store the schedule as the factory did before it declared a class; returns the task id.
    async with maker() as db:
        suffix = uuid.uuid4().hex[:10]
        user = User(username=f"sync-{suffix}", email=f"{suffix}@example.invalid", password_hash="not-a-login")
        project = Project(name=f"sync-{suffix}", config={})
        db.add_all([user, project])
        await db.flush()
        config = sync_task_config(workflow_id="releases", source_kind="releases")
        config.pop(DECLARED)
        task = Task(name="Trace Sync", project_id=project.id, owner_id=user.id, config=config, is_active=True,
                    **SYNC_TASK_FIELDS)
        db.add(task)
        await db.flush()
        db.add_all(sync_task_steps(task_id=task.id, project_id=project.id, workflow_id="releases",
                                   workflow_name="Releases", limit_per_repository=12))
        await db.commit()
        return task.id


async def stored_config(maker, task_id: str) -> dict:
    async with maker() as db:
        return (await db.execute(select(Task.config).where(Task.id == task_id))).scalar_one()


async def queued_run(maker, task_id: str) -> str:
    async with maker() as db:
        task = await db.get(Task, task_id)
        run = TaskRun(task_id=task_id, status="queued", started_at=None, started_by=task.owner_id)
        db.add(run)
        await db.flush()
        db.add(TaskQueueEntry(task_run_id=run.id, status="pending", project_id=task.project_id))
        await db.commit()
        return run.id


async def claimed(maker, run_id: str) -> QueueClaim:
    async with maker() as db:
        claim = await claim_run(db, run_id)
        await db.commit()
    assert claim is not None
    return claim


async def requeue(db, claim: QueueClaim) -> None:
    # Take the run away from its attempt, as a recovery does; the caller commits.
    entry = await db.get(TaskQueueEntry, claim.entry_id, with_for_update=True)
    run = await db.get(TaskRun, claim.run_id, with_for_update=True)
    entry.status, entry.started_at, entry.assigned_at = "pending", None, None
    run.status = "queued"
    await db.flush()


async def run_step(maker, task_id: str, *, claim: QueueClaim | None = None, loaded=None) -> str:
    # Run the sync step up to the tool call; returns the capability class the tool would run with. ``loaded`` is
    # awaited after the run has loaded its task, before the step starts.
    seen: list[str] = []

    async def record(name, params, tool_ctx):
        seen.append(tool_ctx.run_capability["class"])
        return {"created_count": 0}

    async with maker() as db:
        task = await db.get(Task, task_id)
        step = (await db.execute(
            select(TaskStep).where(TaskStep.task_id == task_id, TaskStep.position == 1))).scalar_one()
        if claim is None:
            run = TaskRun(task_id=task_id, status="running", started_by=task.owner_id)
            db.add(run)
        else:
            run = await db.get(TaskRun, claim.run_id)
        await db.commit()
        if loaded is not None:
            await loaded()
        with patch("app.tools.registry.execute_tool", record):
            with guard_progress(db, claim, run) if claim else nullcontext():
                await execute_connector_action(step=step, context={}, db=db, task=task, task_run=run,
                                               render_template_params=lambda params, context: params)
    assert len(seen) == 1
    return seen[0]


def hold_commit(db) -> tuple[asyncio.Event, asyncio.Event]:
    # Make the next commit of ``db`` send its writes, then keep the transaction open until released.
    written, release = asyncio.Event(), asyncio.Event()
    commit = db.commit

    async def held():
        db.commit = commit
        await db.flush()
        written.set()
        await asyncio.wait_for(release.wait(), WAIT_SECONDS)
        await commit()

    db.commit = held
    return written, release


@asynccontextmanager
async def open_edit(maker, edit):
    # Run ``edit(db)`` in its own session and hold its transaction open; yields the function that commits it.
    async with maker() as db:
        written, release = hold_commit(db)
        editing = asyncio.create_task(edit(db))
        waiting = asyncio.create_task(written.wait())
        await asyncio.wait({editing, waiting}, timeout=WAIT_SECONDS, return_when=asyncio.FIRST_COMPLETED)
        waiting.cancel()
        if editing.done():
            await editing  # raises the edit's own error
        assert written.is_set(), "the edit never reached its commit"

        async def finish():
            release.set()
            await asyncio.wait_for(editing, WAIT_SECONDS)

        try:
            yield finish
        finally:
            if not editing.done():
                editing.cancel()
            await asyncio.gather(editing, return_exceptions=True)


async def wait_blocked(maker, count: int = 1) -> None:
    # Wait until PostgreSQL itself reports ``count`` sessions blocked by another session's lock.
    query = text("SELECT count(*) FROM pg_stat_activity "
                 "WHERE datname = current_database() AND cardinality(pg_blocking_pids(pid)) > 0")
    blocked = 0
    async with maker() as db:
        for _ in range(WAIT_SECONDS * 20):
            blocked = (await db.execute(query)).scalar_one()
            await db.rollback()  # pg_stat_activity is a snapshot per transaction
            if blocked >= count:
                return
            await asyncio.sleep(0.05)
    raise AssertionError(f"expected {count} blocked sessions, last saw {blocked}")
