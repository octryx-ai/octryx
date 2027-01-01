"""A stored sync task of a source that is not installed is refused as an intake and changes nothing."""

from __future__ import annotations

import uuid

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.models import Task, User, WorkItemSyncConfig
from app.services.secure_work.intake.registry import SourceRegistry, sync_task_types, use_registry
from app.services.secure_work.intake.scheduled import run_scheduled_intake
from tests.factories import make_project


@pytest.mark.asyncio
@pytest.mark.parametrize(("source_type", "task_type"), [
    ("jira", "secure_work_jira_sync"), ("servicenow", "secure_work_servicenow_sync"),
])
async def test_a_stored_task_of_an_absent_source_is_refused(db, source_type, task_type):
    admin = (await db.execute(select(User).where(User.username == "admin"))).scalar_one()
    project = await make_project(db, name=f"Absent source {uuid.uuid4().hex[:6]}")
    row = WorkItemSyncConfig(name="Stored intake", project_id=project.id, source_type=source_type,
                             source_instance="tracker.example.test", created_by=admin.id, is_active=True)
    db.add(row)
    await db.flush()
    task = Task(dispatch_binding="task_definition", id=str(uuid.uuid4()), name="Stored sync", owner_id=admin.id,
                project_id=project.id, task_type=task_type, config={"sync_config_id": row.id})
    db.add(task)
    await db.commit()

    with use_registry(SourceRegistry()):
        assert task.task_type in sync_task_types(), "the scheduler takes the intake branch, not an agent turn"
        with pytest.raises(HTTPException) as refused:
            await run_scheduled_intake(db, task=task, task_run=None, analyze=None)
    assert (refused.value.status_code, refused.value.detail["code"]) == (409, "intake_task_mismatch")
    await db.refresh(row)
    assert (row.source_type, row.name, row.is_active) == (source_type, "Stored intake", True)
