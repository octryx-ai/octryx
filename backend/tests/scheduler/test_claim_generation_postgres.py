"""Exercise real row locks and the direct API against a competing dispatcher."""

import asyncio
from unittest.mock import AsyncMock

from app.models import Task, TaskQueueEntry, TaskRun
from app.scheduler import TaskScheduler
from tests.alembic_model_parity_support import requires_postgres
from tests.scheduler.scheduler_coordination_postgres_support import _scenario_test, _seed

pytestmark = requires_postgres


async def _competing_starts(maker):
    task_id, _, _ = await _seed(maker)
    async with maker() as db:
        task = await db.get(Task, task_id)
        run = TaskRun(task_id=task_id, status="queued", started_at=None, started_by=task.owner_id)
        db.add(run)
        await db.flush()
        entry = TaskQueueEntry(task_run_id=run.id, status="pending", project_id=task.project_id)
        db.add(entry)
        await db.commit()

    first, second = TaskScheduler(session_factory=maker), TaskScheduler(session_factory=maker)
    first._execute_task = AsyncMock()
    second._execute_task = AsyncMock()
    starts = await asyncio.wait_for(asyncio.gather(
        first._dispatch_queued_runs_once(), second._dispatch_queued_runs_once(),
        TaskScheduler(session_factory=maker).claim_queued_run(run.id),
    ), timeout=20)
    await first._wait_for_dispatched_runs()
    await second._wait_for_dispatched_runs()
    assert starts[0] + starts[1] + int(starts[2] is not None) == 1
    attempts = [s._execute_task.await_args.kwargs["claim"] for s in (first, second) if s._execute_task.await_count]
    if starts[2] is not None:
        attempts.append(starts[2])
    assert len(attempts) == 1 and attempts[0].generation == 1
    async with maker() as db:
        assert (await db.get(TaskRun, run.id)).status == "running"
        assert (await db.get(TaskQueueEntry, entry.id)).attempt_count == 1


test_competing_starts = _scenario_test(_competing_starts)


async def _slot_and_completion(maker):
    from sqlalchemy.orm import selectinload

    from app.models import AgentWorker, Project
    from app.scheduler.dispatch.claims import claim_worker_assignment
    from app.scheduler.dispatch.completion import SupersededAttemptError, finish_attempt
    from tests.services.workers.worker_pool_service_support import _ready_worker

    task_id, _, _ = await _seed(maker)
    async with maker() as db:
        task = await db.get(Task, task_id)
        worker = _ready_worker(await db.get(Project, task.project_id))
        worker.runtime_state.max_parallel_tasks = worker.runtime_state.available_slots = 1
        db.add(worker)
        ids = []
        for _ in range(2):
            run = TaskRun(task_id=task_id, status="queued", started_at=None, started_by=task.owner_id)
            db.add(run)
            await db.flush()
            entry = TaskQueueEntry(task_run_id=run.id, status="pending", project_id=task.project_id)
            db.add(entry)
            await db.flush()
            ids.append(entry.id)
        await db.commit()

    barrier = asyncio.Barrier(2)

    async def compete(key):
        async with maker() as session:
            candidate = await session.get(AgentWorker, worker.id, options=[selectinload(AgentWorker.runtime_state)])
            pending = await session.get(TaskQueueEntry, key)
            attempt = await session.get(TaskRun, pending.task_run_id)
            await barrier.wait()
            claim = await claim_worker_assignment(session, worker=candidate, queue_entry=pending, task_run=attempt)
            await session.commit()
            return claim

    claims = await asyncio.wait_for(asyncio.gather(*(compete(key) for key in ids)), 20)
    assert claims.count(None) == 1
    winner = next(c for c in claims if c is not None)

    async def close():
        async with maker() as session:
            attempt = await session.get(TaskRun, winner.run_id)
            await barrier.wait()
            attempt.status = "success"
            try:
                await finish_attempt(session, winner, attempt, "any")
                await session.commit()
                return True
            except SupersededAttemptError:
                await session.rollback()
                return False

    assert sorted(await asyncio.wait_for(asyncio.gather(close(), close()), 20)) == [False, True]
    async with maker() as db:
        current = await db.get(AgentWorker, worker.id, options=[selectinload(AgentWorker.runtime_state)])
        assert current.runtime_state.active_tasks_count == 0
        assert current.runtime_state.tasks_completed_today == 1


test_slot_and_completion = _scenario_test(_slot_and_completion)
