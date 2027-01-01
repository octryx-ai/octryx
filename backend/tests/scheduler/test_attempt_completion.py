"""A superseded execution must not publish its result or consume another attempt's slot."""

import asyncio
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.models import AgentWorker, Project, TaskQueueEntry, TaskRun
from app.scheduler import TaskScheduler
from app.scheduler.dispatch.claims import claim_run, claim_worker_assignment
from app.scheduler.execution import task_execution as execution
from tests.scheduler.test_claim_generation import _setup
from tests.services.workers.worker_pool_service_support import _queued_task

pytestmark = [pytest.mark.asyncio, pytest.mark.committed_db]


@pytest.mark.parametrize("kind", ["success", "error", "skip", "progress", "cancel", "missing", "unassigned"])
@pytest.mark.parametrize("local", [False, True])
async def test_stale_result_does_not_write(db, auth_user, monkeypatch, kind, local):
    factory, task, entry, worker = await _setup(db, auth_user)
    run = await db.get(TaskRun, entry.task_run_id)
    claim = (await claim_run(db, run.id) if local else
             await claim_worker_assignment(db, worker=worker, queue_entry=entry, task_run=run))
    await db.commit()
    scheduler = TaskScheduler(session_factory=factory)
    effects = [AsyncMock() for _ in range(4)]
    for name, effect in zip(("_handle_failure", "_deliver_output", "_emit_webhook", "_finalize_session_tree"),
                            effects, strict=True):
        monkeypatch.setattr(execution, name, effect)

    async def supersede():
        async with factory() as other:
            current = await other.get(TaskQueueEntry, entry.id)
            newer = await other.get(TaskRun, run.id)
            newer.output = {"owner": "new"}
            if kind == "cancel":
                newer.status = "cancelled"
            elif kind == "missing":
                await other.delete(current)
            elif kind == "unassigned":
                current.status, current.assigned_to = "pending", None
            else:
                current.attempt_count += 1
            await other.commit()

    async def dependencies(*args):
        if kind == "skip":
            await supersede()
        return {"ready": kind != "skip", "unmet": []}

    async def work(session, scheduler, task, task_run, *args, **kwargs):
        await supersede()
        task_run.output = {"owner": "late"}
        if kind == "progress":
            await session.commit()
        task_run.status = "error" if kind == "error" else "success"

    monkeypatch.setattr(execution, "_evaluate_task_dependencies", dependencies)
    monkeypatch.setattr(execution, "_run_task", work)
    await scheduler._execute_task(task.id, task_run_id=run.id, assigned_worker_id=claim.worker_id, claim=claim)
    await db.refresh(run)
    assert run.output == {"owner": "new"} and run.completed_at is None
    assert run.status == ("cancelled" if kind == "cancel" else "running")
    if kind != "missing":
        await db.refresh(entry)
        assert entry.completed_at is None and entry.status in {"pending", "in_progress"}
    await db.refresh(worker.runtime_state)
    assert worker.runtime_state.active_tasks_count == int(not local)
    assert worker.runtime_state.tasks_completed_today == 0
    for effect in effects:
        effect.assert_not_awaited()


async def test_two_runs_contend_for_one_slot(db, auth_user):
    factory, _, entry, worker = await _setup(db, auth_user)
    worker.runtime_state.max_parallel_tasks = worker.runtime_state.available_slots = 1
    project = await db.get(Project, worker.project_id)
    _, second = await _queued_task(db, project=project, owner=auth_user)
    barrier = asyncio.Barrier(2)

    async def compete(entry_id):
        async with factory() as session:
            candidate = await session.get(AgentWorker, worker.id, options=[selectinload(AgentWorker.runtime_state)])
            pending = await session.get(TaskQueueEntry, entry_id)
            run = await session.get(TaskRun, pending.task_run_id)
            await asyncio.wait_for(barrier.wait(), 5)
            claim = await claim_worker_assignment(session, worker=candidate, queue_entry=pending, task_run=run)
            await session.commit()
            return claim

    claims = await asyncio.gather(compete(entry.id), compete(second.id))
    assert claims.count(None) == 1
    for item in (entry, second):
        await db.refresh(item)
    assert sorted([entry.status, second.status]) == ["in_progress", "pending"]
    assert entry.attempt_count + second.attempt_count == 1
    statuses = await db.scalars(select(TaskRun.status).where(TaskRun.id.in_([entry.task_run_id, second.task_run_id])))
    assert sorted(statuses) == ["queued", "running"]
    await db.refresh(worker.runtime_state)
    assert (worker.runtime_state.active_tasks_count, worker.runtime_state.available_slots) == (1, 0)


@pytest.mark.parametrize("kind", ["inactive", "duplicate", "cancel", "flush_error"])
async def test_interrupted_claim_does_not_leak_capacity(db, auth_user, monkeypatch, kind):
    from types import SimpleNamespace

    from app import runtime_lifecycle
    from app.services.admin.task.task_run_control import cancel_task_run

    factory, task, entry, worker = await _setup(db, auth_user)
    run = await db.get(TaskRun, entry.task_run_id)
    claim = await claim_worker_assignment(db, worker=worker, queue_entry=entry, task_run=run)
    task.is_active = kind != "inactive"
    await db.commit()
    scheduler = TaskScheduler(session_factory=factory)
    if kind == "duplicate":
        scheduler._active_task_ids.add(task.id)
        scheduler._running_task_run_ids[task.id] = "different-run"
    if kind == "cancel":
        monkeypatch.setattr(runtime_lifecycle, "get_task_scheduler", lambda: SimpleNamespace(cancel_task=lambda _: None))
        await cancel_task_run(db, task_id=task.id, run_id=run.id)
        await cancel_task_run(db, task_id=task.id, run_id=run.id)
    if kind == "flush_error":
        async def fail_flush(session, *args, **kwargs):
            session.add(TaskRun(task_id=task.id, started_by=None))
            await session.flush()

        monkeypatch.setattr(execution, "_run_agent_turn", fail_flush)
        monkeypatch.setattr(execution, "_handle_failure", AsyncMock())
        monkeypatch.setattr(execution, "_deliver_output", AsyncMock())
        monkeypatch.setattr(execution, "_emit_webhook", AsyncMock(return_value=run))
        monkeypatch.setattr(execution, "_finalize_session_tree", AsyncMock())
    await scheduler._execute_task(task.id, task_run_id=run.id, assigned_worker_id=worker.id, claim=claim)
    await db.refresh(entry)
    await db.refresh(run)
    await db.refresh(worker.runtime_state)
    assert (worker.runtime_state.active_tasks_count, worker.runtime_state.available_slots) == (0, 3)
    assert entry.assigned_to is None
    assert run.status == {"inactive": "skipped", "duplicate": "queued", "cancel": "cancelled",
                          "flush_error": "error"}[kind]
    assert entry.status == {"inactive": "skipped", "duplicate": "pending", "cancel": "cancelled",
                            "flush_error": "failed"}[kind]


async def test_active_old_generation_cannot_swallow_reassignment(db, auth_user):
    from dataclasses import replace

    factory, task, entry, worker = await _setup(db, auth_user)
    run = await db.get(TaskRun, entry.task_run_id)
    claim = await claim_worker_assignment(db, worker=worker, queue_entry=entry, task_run=run)
    await db.commit()
    scheduler = TaskScheduler(session_factory=factory)
    scheduler._active_task_ids.add(task.id)
    scheduler._running_task_run_ids[task.id] = run.id
    scheduler._active_claims = {task.id: claim}
    await scheduler._execute_task(task.id, task_run_id=run.id, assigned_worker_id=worker.id, claim=claim)
    await db.refresh(entry)
    assert entry.status == "in_progress"
    scheduler._active_claims[task.id] = replace(claim, generation=claim.generation - 1)
    await scheduler._execute_task(task.id, task_run_id=run.id, assigned_worker_id=worker.id, claim=claim)
    await db.refresh(entry)
    await db.refresh(worker.runtime_state)
    assert entry.status == "pending" and worker.runtime_state.available_slots == 3


async def test_cancel_during_admission_never_starts_work(db, auth_user, monkeypatch):
    factory, task, entry, _ = await _setup(db, auth_user)
    scheduler = TaskScheduler(session_factory=factory)
    claim = await scheduler.claim_queued_run(entry.task_run_id)

    async def cancel(*args, **kwargs):
        async with factory() as other:
            run = await other.get(TaskRun, claim.run_id)
            run.status = "cancelled"
            await other.commit()
        return True

    work = AsyncMock()
    monkeypatch.setattr(execution, "_admitted_to_start", cancel)
    monkeypatch.setattr(execution, "_run_task", work)
    await scheduler._execute_task(task.id, task_run_id=claim.run_id, claim=claim)
    work.assert_not_awaited()
