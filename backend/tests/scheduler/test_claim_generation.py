"""Independent dispatchers must agree on one owner of a queued run."""

import asyncio

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlalchemy.orm import selectinload

from app.models import AgentWorker, Project, TaskQueueEntry, TaskRun
from app.scheduler import TaskScheduler
from app.scheduler.dispatch import loop
from tests.services.workers.worker_pool_service_support import _queued_task, _ready_worker

pytestmark = [pytest.mark.asyncio, pytest.mark.committed_db]


async def _setup(db, auth_user):
    project = await db.scalar(select(Project).where(Project.name == "acme-orders"))
    worker = _ready_worker(project)
    db.add(worker)
    task, entry = await _queued_task(db, project=project, owner=auth_user)
    await db.commit()
    return async_sessionmaker(db.bind, expire_on_commit=False), task, entry, worker


@pytest.mark.parametrize("modes", [("local", "local"), ("local", "worker"), ("worker", "worker")])
async def test_two_dispatchers_only_spawn_once(db, auth_user, monkeypatch, modes):
    factory, task, entry, worker = await _setup(db, auth_user)
    barrier = asyncio.Barrier(2)
    started = []
    choices = iter(modes)

    async def choose(session, **kwargs):
        choice = next(choices)
        candidate = await session.get(AgentWorker, worker.id, options=[selectinload(AgentWorker.runtime_state)])
        await asyncio.wait_for(barrier.wait(), 5)
        return (candidate, "selected") if choice == "worker" else (None, "no_available_workers")

    async def record(task_id, **kwargs):
        started.append((task_id, kwargs))

    monkeypatch.setattr(loop, "select_dispatch_worker", choose)
    schedulers = [TaskScheduler(session_factory=factory) for _ in modes]
    for scheduler in schedulers:
        monkeypatch.setattr(scheduler, "_execute_task", record)
    results = await asyncio.gather(*(s._dispatch_queued_runs_once() for s in schedulers))
    for scheduler in schedulers:
        await scheduler._wait_for_dispatched_runs()
    assert sorted(results) == [0, 1]
    assert len(started) == 1 and started[0][0] == task.id
    await db.refresh(entry)
    await db.refresh(worker.runtime_state)
    assert entry.attempt_count == 1
    assert worker.runtime_state.active_tasks_count == int(entry.assigned_to is not None)
    assert started[0][1]["claim"].generation == entry.attempt_count


@pytest.mark.parametrize("backend", ["database", "redis"])
@pytest.mark.parametrize("use_worker", [True, False])
async def test_direct_claim_beats_dispatcher_with_stale_read(db, auth_user, monkeypatch, backend, use_worker):
    factory, _, entry, worker = await _setup(db, auth_user)
    entry.queue_backend = backend
    await db.commit()
    scheduler = TaskScheduler(session_factory=factory)
    api = TaskScheduler(session_factory=factory)
    if backend == "redis":
        from unittest.mock import AsyncMock

        pop = AsyncMock(side_effect=[({"entry_id": entry.id}, "redis://queue"), (None, None)])
        monkeypatch.setattr(scheduler, "_pop_next_redis_queue_entry", pop)
        monkeypatch.setattr(loop.redis_queue_service, "remove_task_queue_entry", AsyncMock())

    async def choose(session, **kwargs):
        claim = await api.claim_queued_run(entry.task_run_id)
        assert claim.generation == 1
        candidate = await session.get(AgentWorker, worker.id, options=[selectinload(AgentWorker.runtime_state)])
        return (candidate, "selected") if use_worker else (None, "no_available_workers")

    monkeypatch.setattr(loop, "select_dispatch_worker", choose)
    assert await scheduler._dispatch_queued_runs_once() == 0
    await db.refresh(entry)
    await db.refresh(worker.runtime_state)
    assert entry.attempt_count == 1 and entry.assigned_to is None
    assert worker.runtime_state.active_tasks_count == 0


async def test_terminal_run_rolls_back_just_its_own_claim(db, auth_user):
    from app.scheduler.dispatch.claims import claim_worker_assignment

    factory, _, entry, worker = await _setup(db, auth_user)
    run = await db.get(TaskRun, entry.task_run_id)
    async with factory() as other:
        cancelled = await other.get(TaskRun, run.id)
        cancelled.status = "cancelled"
        await other.commit()
    worker.name = "Still available"
    assert await claim_worker_assignment(db, worker=worker, queue_entry=entry, task_run=run) is None
    await db.commit()
    await db.refresh(entry)
    await db.refresh(worker.runtime_state)
    await db.refresh(worker, ["name"])
    assert entry.status == "pending" and entry.attempt_count == 0
    assert worker.runtime_state.active_tasks_count == 0 and worker.name == "Still available"


async def test_reassignment_to_same_worker_rejects_old_attempt_before_execution(db, auth_user, monkeypatch):
    from app.scheduler.dispatch.claims import claim_worker_assignment, owns_claim

    factory, task, entry, worker = await _setup(db, auth_user)
    run = await db.get(TaskRun, entry.task_run_id)
    args = dict(worker=worker, queue_entry=entry, task_run=run)
    first = await claim_worker_assignment(db, **args)
    assert await claim_worker_assignment(db, **args) is None
    assert worker.runtime_state.active_tasks_count == 1
    entry.status, entry.started_at, entry.assigned_to = "pending", None, None
    run.status = "queued"
    worker.runtime_state.active_tasks_count = 0
    await db.commit()
    second = await claim_worker_assignment(db, **args)
    await db.commit()
    assert (first.generation, second.generation) == (1, 2)
    assert await owns_claim(db, second, task.id) and not await owns_claim(db, first, task.id)
    scheduler = TaskScheduler(session_factory=factory)

    async def unexpected(*args, **kwargs):
        pytest.fail("a superseded attempt reached admission")

    monkeypatch.setattr("app.scheduler.execution.task_execution._admitted_to_start", unexpected)
    await scheduler._execute_task(task.id, task_run_id=run.id, assigned_worker_id=worker.id, claim=first)


async def test_rollback_does_not_publish_an_attempt(db, auth_user):
    from app.scheduler.dispatch.claims import claim_run

    factory, _, entry, _ = await _setup(db, auth_user)
    async with factory() as other:
        assert await claim_run(other, entry.task_run_id)
        await other.rollback()
    async with factory() as reader:
        fresh = await reader.get(TaskQueueEntry, entry.id)
        assert fresh.status == "pending" and fresh.attempt_count == 0


async def test_simultaneous_direct_claims_return_one_attempt(db, auth_user):
    factory, _, entry, _ = await _setup(db, auth_user)
    claims = await asyncio.gather(*(TaskScheduler(session_factory=factory).claim_queued_run(entry.task_run_id)
                                    for _ in range(2)))
    assert claims.count(None) == 1
    winner = next(claim for claim in claims if claim is not None)
    assert (winner.entry_id, winner.generation) == (entry.id, 1)


async def test_missing_attempt_cannot_join_an_existing_run(db, auth_user, monkeypatch):
    factory, task, entry, _ = await _setup(db, auth_user)
    scheduler = TaskScheduler(session_factory=factory)
    assert await scheduler.claim_queued_run(entry.task_run_id)

    async def unexpected(*args, **kwargs):
        pytest.fail("execution without a claim reached admission")

    monkeypatch.setattr("app.scheduler.execution.task_execution._admitted_to_start", unexpected)
    await scheduler._execute_task(task.id, task_run_id=entry.task_run_id)
