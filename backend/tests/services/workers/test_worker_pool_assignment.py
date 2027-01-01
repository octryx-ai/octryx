"""Claiming a worker assignment blocks without free slots, and releasing it is idempotent and never makes slots negative."""

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.models import Project, TaskRun
from app.scheduler.dispatch.claims import claim_worker_assignment
from app.scheduler.dispatch.completion import SupersededAttemptError, finish_attempt
from tests.services.workers.worker_pool_service_support import _queued_task, _ready_worker


@pytest.mark.asyncio
async def test_claim_worker_assignment_blocks_when_worker_has_no_slots(db, auth_user):
    project = (await db.execute(select(Project).where(Project.name == "acme-orders"))).scalar_one()
    worker = _ready_worker(project, name="Full Worker")
    worker.runtime_state.active_tasks_count = 1
    worker.runtime_state.max_parallel_tasks = 1
    worker.runtime_state.available_slots = 0
    db.add(worker)
    task, queue_entry = await _queued_task(
        db,
        project=project,
        owner=auth_user,
        config={"required_domain": "kubernetes"},
        required_domain="kubernetes",
        priority=8,
    )
    task_run = (await db.execute(select(TaskRun).where(TaskRun.task_id == task.id))).scalar_one()

    with pytest.raises(HTTPException) as exc_info:
        await claim_worker_assignment(db, worker=worker, queue_entry=queue_entry, task_run=task_run)

    assert exc_info.value.status_code == 409
    assert worker.runtime_state.active_tasks_count == 1
    assert worker.runtime_state.available_slots == 0
    assert queue_entry.assigned_to is None
    assert queue_entry.status == "pending"


@pytest.mark.asyncio
async def test_release_worker_assignment_is_idempotent_and_restores_slots(db, auth_user):
    project = (await db.execute(select(Project).where(Project.name == "acme-orders"))).scalar_one()
    worker = _ready_worker(project, name="Release Worker")
    worker.runtime_state.active_tasks_count = 1
    worker.runtime_state.max_parallel_tasks = 2
    worker.runtime_state.available_slots = 1
    db.add(worker)
    task, queue_entry = await _queued_task(
        db,
        project=project,
        owner=auth_user,
        config={"required_domain": "kubernetes"},
        required_domain="kubernetes",
        priority=9,
    )
    task_run = (await db.execute(select(TaskRun).where(TaskRun.task_id == task.id))).scalar_one()
    worker.runtime_state.active_tasks_count = 0
    claim = await claim_worker_assignment(db, worker=worker, queue_entry=queue_entry, task_run=task_run)
    assert claim is not None
    await db.commit()
    task_run.status = "success"
    await finish_attempt(db, claim, task_run, "kubernetes")
    await db.flush()
    with pytest.raises(SupersededAttemptError):
        await finish_attempt(db, claim, task_run, "kubernetes")

    assert worker.runtime_state.active_tasks_count == 0
    assert worker.runtime_state.available_slots == 2
    assert worker.runtime_state.tasks_completed_today == 1
    assert worker.runtime_state.incidents_resolved_today == 1
    assert queue_entry.assigned_to is None
    assert queue_entry.status == "completed"


@pytest.mark.asyncio
async def test_release_worker_assignment_failure_never_makes_slots_negative(db, auth_user):
    project = (await db.execute(select(Project).where(Project.name == "acme-orders"))).scalar_one()
    worker = _ready_worker(project, name="Failure Release Worker")
    worker.runtime_state.active_tasks_count = 0
    worker.runtime_state.max_parallel_tasks = 2
    worker.runtime_state.available_slots = 2
    db.add(worker)
    task, queue_entry = await _queued_task(
        db,
        project=project,
        owner=auth_user,
        config={"required_domain": "kubernetes"},
        required_domain="kubernetes",
        priority=7,
    )
    task_run = (await db.execute(select(TaskRun).where(TaskRun.task_id == task.id))).scalar_one()
    worker.runtime_state.active_tasks_count = 0
    claim = await claim_worker_assignment(db, worker=worker, queue_entry=queue_entry, task_run=task_run)
    assert claim is not None
    await db.commit()
    worker.runtime_state.active_tasks_count = 0
    task_run.error = "failed"
    task_run.status = "error"
    await finish_attempt(db, claim, task_run, "kubernetes")
    await db.flush()

    assert worker.runtime_state.active_tasks_count == 0
    assert worker.runtime_state.available_slots == 2
    assert worker.runtime_state.tasks_completed_today == 0
    assert queue_entry.assigned_to is None
    assert queue_entry.status == "failed"
    assert queue_entry.last_error == "failed"
