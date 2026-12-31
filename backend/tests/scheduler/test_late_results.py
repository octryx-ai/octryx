"""A result that outlived its process lease is kept once, unless a newer decision replaced the attempt."""

from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import select
from sqlalchemy.exc import OperationalError

from app.models import AuditLog, Session, TaskQueueEntry, TaskRun, WorkerRuntimeState
from app.scheduler.execution import task_execution as execution
from app.scheduler.execution import task_run_kinds
from app.services.restart_recovery.interrupted_turns import settle_interrupted_turns
from app.services.runtime_ownership.process_lease import renew_process_lease
from app.services.runtime_ownership.task_runs import ERROR_OWNER_GONE, settle_orphaned_task_runs
from app.services.runtime_ownership.worker import RuntimeOwnershipWorker
from app.time_utils import utc_now
from tests.scheduler.test_claim_settlement import _failing_finish, attempt  # noqa: F401 - fixture

pytestmark = [pytest.mark.asyncio, pytest.mark.committed_db]
RUN_TASK = execution._run_task


async def _swept_by_another_process(claimed):
    async with claimed.factory() as other:
        await renew_process_lease(other, ttl=timedelta(minutes=-1))
        await other.commit()
        assert len(await settle_orphaned_task_runs(other)) == 1
        await other.commit()


def _work(monkeypatch, claimed, *, status="success", error=None, then=None):
    async def work(session, scheduler, task, task_run, *args, **kwargs):
        await _swept_by_another_process(claimed)
        if then:
            await then()
        task_run.status, task_run.error, task_run.output = status, error, {"answer": 42}

    monkeypatch.setattr(execution, "_run_task", work)


def _assert_no_effects(claimed):
    for effect in claimed.effects.values():
        effect.assert_not_awaited()


async def test_outage_longer_than_the_lease_keeps_the_result(attempt, monkeypatch):  # noqa: F811
    failures = {"left": 99}
    _failing_finish(monkeypatch, failures)
    with pytest.raises(OperationalError):
        await attempt.execute()
    await _swept_by_another_process(attempt)
    assert await attempt.state() == ("error", "failed", 0)
    failures["left"] = 0
    owner = RuntimeOwnershipWorker(attempt.factory, settle=settle_interrupted_turns)
    for _ in range(2):
        await owner.renew()
        await owner.sweep()
        await attempt.scheduler._wait_for_dispatched_runs()
    assert await attempt.state() == ("success", "completed", 0)
    assert attempt.run.output == {"answer": 42} and attempt.run.error is None and attempt.entry.last_error is None
    attempt.effects["_deliver_output"].assert_awaited_once()
    attempt.effects["_emit_webhook"].assert_awaited_once()
    async with attempt.factory() as db:
        logs = (await db.scalars(select(AuditLog).where(AuditLog.resource_id == attempt.run.id))).all()
    assert sorted(row.details["decision"] for row in logs) == ["interrupt", "late_result"]


async def test_sweep_during_work_keeps_the_result_and_other_slots(attempt, monkeypatch):  # noqa: F811
    async def reuse_slot():
        async with attempt.factory() as other:
            runtime = await other.get(WorkerRuntimeState, attempt.worker.id)
            runtime.active_tasks_count = 1
            await other.commit()

    _work(monkeypatch, attempt, then=reuse_slot)
    await attempt.execute()
    assert await attempt.state() == ("success", "completed", 1)
    attempt.effects["_deliver_output"].assert_awaited_once()
    await attempt.execute()
    attempt.effects["_deliver_output"].assert_awaited_once()


async def test_late_failure_is_recorded_without_a_retry(attempt, monkeypatch):  # noqa: F811
    _work(monkeypatch, attempt, status="error", error="turn_failed")
    await attempt.execute()
    assert await attempt.state() == ("error", "failed", 0)
    assert attempt.run.error == "turn_failed" and attempt.run.output == {"answer": 42}
    _assert_no_effects(attempt)


@pytest.mark.parametrize("change", ["generation", "cancelled", "other_error", "other_owner"])
async def test_newer_decision_wins_over_a_late_result(attempt, monkeypatch, change):  # noqa: F811
    async def replace():
        async with attempt.factory() as other:
            entry = await other.get(TaskQueueEntry, attempt.entry.id)
            run = await other.get(TaskRun, attempt.run.id)
            if change == "generation":
                entry.attempt_count += 1
            elif change == "cancelled":
                run.status = entry.status = "cancelled"
            elif change == "other_error":
                run.error = entry.last_error = "closed for another reason"
            else:
                run.owner_process_id = "another-process"
            await other.commit()

    _work(monkeypatch, attempt, then=replace)
    await attempt.execute()
    expected = "cancelled" if change == "cancelled" else "error"
    assert (await attempt.state())[0] == expected
    assert attempt.run.output is None
    _assert_no_effects(attempt)


async def test_newer_run_keeps_the_receipt_but_not_the_dispatch(attempt, monkeypatch):  # noqa: F811
    async def start_again():
        async with attempt.factory() as other:
            newer = TaskRun(task_id=attempt.task.id, status="queued", started_by=attempt.run.started_by)
            other.add(newer)
            await other.flush()
            other.add(TaskQueueEntry(task_run_id=newer.id, project_id=attempt.entry.project_id, queued_at=utc_now()))
            await other.commit()

    _work(monkeypatch, attempt, then=start_again)
    await attempt.execute()
    assert await attempt.state() == ("success", "completed", 0)
    assert attempt.run.output == {"answer": 42}
    _assert_no_effects(attempt)


async def test_failure_without_a_result_leaves_the_interruption(attempt, monkeypatch):  # noqa: F811
    async def lose(*args):
        await _swept_by_another_process(attempt)
        raise OperationalError("SELECT 1", {}, ConnectionError("connection lost"))

    monkeypatch.setattr(execution, "_admitted_to_start", lose)
    with pytest.raises(OperationalError):
        await attempt.execute()
    await attempt.state()
    assert attempt.run.error == ERROR_OWNER_GONE
    _assert_no_effects(attempt)


async def test_agent_turn_swept_before_its_verdict_keeps_the_reply(attempt, monkeypatch):  # noqa: F811
    async def run_agent(db, task, prompt, *, on_session_ready, **kwargs):
        session = Session(user_id=task.owner_id, project_id=task.project_id, agent_type="change", status="active")
        db.add(session)
        await db.flush()
        await on_session_ready(session)
        await db.commit()
        await _swept_by_another_process(attempt)
        return session, {"status": "completed", "response": "done"}

    admitted = SimpleNamespace(agent_definition=None, runtime_target_id=None, thinking_level=None)
    monkeypatch.setattr(task_run_kinds, "_turn_setup", AsyncMock(return_value=(admitted, "go", {}, None, None)))
    monkeypatch.setattr(attempt.scheduler, "_run_agent_for_task", run_agent)
    monkeypatch.setattr(execution, "_run_task", RUN_TASK)
    await attempt.execute()
    assert await attempt.state() == ("success", "completed", 0)
    assert attempt.run.output["response"] == "done" and attempt.run.session_id
    attempt.effects["_deliver_output"].assert_awaited_once()
