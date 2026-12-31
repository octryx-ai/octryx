"""A database failure around start or completion must not hold a claim while its process lives."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from sqlalchemy.exc import OperationalError

from app.models import TaskQueueEntry, TaskRun
from app.scheduler import TaskScheduler
from app.scheduler.dispatch import completion
from app.scheduler.dispatch.claims import claim_worker_assignment
from app.scheduler.execution import activation, task_run_kinds
from app.scheduler.execution import task_execution as execution
from app.services.restart_recovery.interrupted_turns import settle_interrupted_turns
from app.services.runtime_ownership.process_lease import renew_process_lease
from app.services.runtime_ownership.worker import RuntimeOwnershipWorker
from tests.scheduler.test_claim_generation import _setup

pytestmark = [pytest.mark.asyncio, pytest.mark.committed_db]
FOLLOW_UPS = ("_handle_failure", "_deliver_output", "_emit_webhook", "_finalize_session_tree")


def _db_error():
    return OperationalError("SELECT 1", {}, ConnectionError("connection lost"))


@pytest.fixture
async def attempt(db, auth_user, monkeypatch):
    factory, task, entry, worker = await _setup(db, auth_user)
    await renew_process_lease(db)
    run = await db.get(TaskRun, entry.task_run_id)
    claim = await claim_worker_assignment(db, worker=worker, queue_entry=entry, task_run=run)
    await db.commit()
    effects = {name: AsyncMock() for name in FOLLOW_UPS}
    for name, effect in effects.items():
        monkeypatch.setattr(execution, name, effect)

    async def work(session, scheduler, task, task_run, *args, **kwargs):
        task_run.status, task_run.output = "success", {"answer": 42}

    monkeypatch.setattr(execution, "_run_task", work)
    scheduler = TaskScheduler(session_factory=factory)

    async def execute():
        await scheduler._execute_task(task.id, task_run_id=run.id, assigned_worker_id=worker.id, claim=claim)

    async def state():
        for row in (run, entry, worker.runtime_state):
            await db.refresh(row)
        return run.status, entry.status, worker.runtime_state.active_tasks_count

    return SimpleNamespace(factory=factory, task=task, entry=entry, worker=worker, run=run, claim=claim,
                           effects=effects, scheduler=scheduler, execute=execute, state=state)


def _failing_finish(monkeypatch, failures):
    real, calls = completion.finish_attempt, []

    async def finish(db, *args):
        entry = await real(db, *args)
        calls.append(1)
        if len(calls) <= failures["left"]:
            raise _db_error()
        return entry

    from app.scheduler.execution import attempt_settlement

    monkeypatch.setattr(attempt_settlement, "RETRY_DELAYS", (0, 0))
    monkeypatch.setattr(attempt_settlement, "finish_attempt", finish)
    monkeypatch.setattr(execution, "finish_attempt", finish)
    return calls


async def test_start_failure_closes_the_claim(attempt, monkeypatch):
    monkeypatch.setattr(execution, "_admitted_to_start", AsyncMock(side_effect=_db_error()))
    await attempt.execute()
    assert await attempt.state() == ("error", "failed", 0)
    assert "OperationalError" in attempt.run.error and "connection lost" not in attempt.run.error
    attempt.effects["_handle_failure"].assert_awaited_once()


async def test_completion_failure_keeps_the_result(attempt, monkeypatch):
    calls = _failing_finish(monkeypatch, {"left": 1})
    await attempt.execute()
    assert await attempt.state() == ("success", "completed", 0)
    assert attempt.run.output == {"answer": 42} and len(calls) == 2
    assert attempt.worker.runtime_state.tasks_completed_today == 1
    attempt.effects["_handle_failure"].assert_not_awaited()
    attempt.effects["_deliver_output"].assert_awaited_once()


async def test_sweep_finishes_what_bounded_retries_could_not(attempt, monkeypatch):
    failures = {"left": 99}
    calls = _failing_finish(monkeypatch, failures)
    with pytest.raises(OperationalError):
        await attempt.execute()
    assert len(calls) == 4  # the attempt itself and three fresh sessions
    assert await attempt.state() == ("running", "in_progress", 1)
    assert not attempt.scheduler._active_task_ids
    sweeper = RuntimeOwnershipWorker(attempt.factory, settle=settle_interrupted_turns)
    await sweeper.sweep()
    assert (await attempt.state())[0] == "running"
    failures["left"] = 0
    await sweeper.sweep()
    await attempt.scheduler._wait_for_dispatched_runs()
    assert await attempt.state() == ("success", "completed", 0)
    assert attempt.run.output == {"answer": 42}
    await sweeper.sweep()
    attempt.effects["_deliver_output"].assert_awaited_once()


@pytest.mark.parametrize("change", ["generation", "cancelled"])
async def test_newer_owner_is_not_overwritten(attempt, monkeypatch, change):
    async def lose(*args):
        async with attempt.factory() as other:
            if change == "generation":
                (await other.get(TaskQueueEntry, attempt.entry.id)).attempt_count += 1
            else:
                (await other.get(TaskRun, attempt.run.id)).status = "cancelled"
            await other.commit()
        raise _db_error()

    monkeypatch.setattr(execution, "_admitted_to_start", lose)
    with pytest.raises(OperationalError):
        await attempt.execute()
    await RuntimeOwnershipWorker(attempt.factory, settle=settle_interrupted_turns).sweep()
    if change == "generation":
        assert await attempt.state() == ("running", "in_progress", 1)
    else:
        assert (await attempt.state())[0] == "cancelled"
    assert attempt.run.output is None
    for effect in attempt.effects.values():
        effect.assert_not_awaited()


async def test_unwritable_result_ends_as_a_visible_error(attempt, monkeypatch):
    async def work(session, scheduler, task, task_run, *args, **kwargs):
        task_run.status, task_run.output = "success", {"bad": object()}

    monkeypatch.setattr(execution, "_run_task", work)
    await attempt.execute()
    assert await attempt.state() == ("error", "failed", 0)
    assert "task_result_unwritable" in attempt.run.error


async def test_failed_deferral_returns_the_run_to_the_queue(attempt, monkeypatch):
    attempt.scheduler._active_task_ids.add(attempt.task.id)
    monkeypatch.setattr(activation, "defer_attempt", AsyncMock(side_effect=_db_error()))
    await attempt.execute()
    assert await attempt.state() == ("queued", "pending", 0)


async def test_intake_work_is_committed_before_it_counts_as_success(monkeypatch):
    from app.services.secure_work.intake import scheduled

    monkeypatch.setattr(scheduled, "run_scheduled_intake", AsyncMock(return_value={}))
    run = SimpleNamespace(status="running")
    session = SimpleNamespace(commit=AsyncMock(side_effect=_db_error()))
    analyze = AsyncMock()
    scheduler = SimpleNamespace(analyze_after_intake=analyze)
    with pytest.raises(OperationalError):
        await task_run_kinds._run_intake(session, scheduler, SimpleNamespace(id="t", task_type="sync"), run)
    assert run.status == "running"
    assert scheduled.run_scheduled_intake.await_args.kwargs["analyze"] is analyze
