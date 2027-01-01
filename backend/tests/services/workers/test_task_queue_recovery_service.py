"""Tests for task queue entry recovery service (R-9)."""

import uuid
from datetime import timedelta

import pytest
from sqlalchemy import select

from app.models import AgentWorker, Project, Task, TaskQueueEntry, TaskRun
from app.services.runtime_ownership.task_runs import settle_orphaned_task_runs


async def _worker(db, worker_id: str) -> str:
    if await db.get(AgentWorker, worker_id) is None:
        project = (await db.execute(select(Project).where(Project.name == "acme-orders"))).scalar_one()
        db.add(AgentWorker(id=worker_id, project_id=project.id, name=worker_id, role="SRE", is_active=True))
        await db.flush()
    return worker_id


async def _task_run(db) -> str:
    task = Task(dispatch_binding="task_definition", id=str(uuid.uuid4()), name="Queued task", description="test",
                task_type="agent_run", agent_type="change", is_active=True, owner_id="user-1")
    db.add(task)
    await db.flush()
    run = TaskRun(id=str(uuid.uuid4()), task_id=task.id, status="running", started_by="user-1", input_={})
    db.add(run)
    await db.flush()
    return run.id


@pytest.mark.asyncio
async def test_recover_stale_task_queue_entries(db):
    from app.time_utils import utc_now
    now = utc_now()

    # Stale entry
    stale_entry = TaskQueueEntry(
        id=str(uuid.uuid4()),
        task_run_id=await _task_run(db),
        task_type="scheduled_task",
        status="in_progress",
        assigned_to=await _worker(db, "worker-dead"),
        last_heartbeat=now - timedelta(minutes=60),
    )
    db.add(stale_entry)

    # Fresh entry
    fresh_entry = TaskQueueEntry(
        id=str(uuid.uuid4()),
        task_run_id=await _task_run(db),
        task_type="scheduled_task",
        status="in_progress",
        assigned_to=await _worker(db, "worker-alive"),
        last_heartbeat=now - timedelta(minutes=5),
    )
    db.add(fresh_entry)
    await db.commit()

    runs = await settle_orphaned_task_runs(db)
    assert len(runs) == 1
    assert stale_entry.status == "failed"
    assert runs[0].status == "error"
    assert stale_entry.assigned_to is None
    assert stale_entry.last_heartbeat == now - timedelta(minutes=60)
    assert fresh_entry.status == "in_progress"


@pytest.mark.asyncio
async def test_recover_stale_task_queue_entries_no_heartbeat(db):
    entry = TaskQueueEntry(
        id=str(uuid.uuid4()),
        task_run_id=await _task_run(db),
        task_type="scheduled_task",
        status="in_progress",
        assigned_to=await _worker(db, "worker-dead"),
        last_heartbeat=None,
    )
    db.add(entry)
    await db.commit()

    runs = await settle_orphaned_task_runs(db)
    assert len(runs) == 1


@pytest.mark.asyncio
async def test_recover_stale_task_queue_entries_none_stale(db):
    from app.time_utils import utc_now
    entry = TaskQueueEntry(
        id=str(uuid.uuid4()),
        task_run_id=await _task_run(db),
        task_type="scheduled_task",
        status="in_progress",
        assigned_to=await _worker(db, "worker-1"),
        last_heartbeat=utc_now() - timedelta(minutes=5),
    )
    db.add(entry)
    await db.commit()

    runs = await settle_orphaned_task_runs(db)
    assert runs == []
