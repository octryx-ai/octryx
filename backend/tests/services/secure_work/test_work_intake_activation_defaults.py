"""A new Work intake is off until somebody turns it on; a stored activation is never changed by saving settings."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import select

from app.models import Project, Scheduler, Task, User, UserProject, WorkItemSyncConfig
from app.services.secure_work.jira.jira_sync_config import create_jira_sync_config, update_jira_sync_config
from app.services.secure_work.servicenow.intake import put_intake

SCHEDULE = {"schedule": {"preset": "every_15_min"}}


async def _workspace(db) -> tuple[str, User]:
    admin = (await db.execute(select(User).where(User.username == "admin"))).scalar_one()
    project = Project(name=f"defaults-{uuid.uuid4().hex[:8]}", config={})
    db.add(project)
    await db.flush()
    db.add(UserProject(user_id=admin.id, project_id=project.id, role="admin"))
    await db.commit()
    return project.id, admin


async def _scheduled(db, config_id: str) -> list[bool]:
    tasks = (await db.execute(select(Task).where(
        Task.config["sync_config_id"].as_string() == config_id))).scalars().all()
    schedulers = (await db.execute(select(Scheduler).where(
        Scheduler.task_id.in_([task.id for task in tasks])))).scalars().all()
    return [row.is_active for row in (*tasks, *schedulers)]


def _jira(project_id: str, **values) -> dict:
    return {"name": "Desk", "project_id": project_id, "connection_id": "default",
            "filters": {"project_keys": ["OPS"]}, **values}


@pytest.mark.parametrize("source_type", ["jira", "servicenow", "custom_rest"])
async def test_a_stored_intake_without_an_activation_is_inactive(db, source_type):
    project_id, admin = await _workspace(db)
    row = WorkItemSyncConfig(name="new", project_id=project_id, source_type=source_type, created_by=admin.id)
    db.add(row)
    await db.commit()
    await db.refresh(row)
    assert row.is_active is False


@pytest.mark.parametrize(("values", "active"), [({}, False), ({"is_active": False}, False), ({"is_active": True}, True)])
async def test_a_jira_intake_is_active_only_when_the_payload_says_so(db, values, active):
    project_id, admin = await _workspace(db)
    created = await create_jira_sync_config(db, current_user=admin, payload=_jira(project_id, **values))
    assert created["is_active"] is active


async def test_saving_jira_settings_keeps_the_stored_activation(db):
    project_id, admin = await _workspace(db)
    for active in (True, False):
        created = await create_jira_sync_config(db, current_user=admin, payload=_jira(project_id, is_active=active))
        updated = await update_jira_sync_config(db, config_id=created["id"], current_user=admin,
                                                payload={"name": "Renamed"})
        assert (updated["name"], updated["is_active"]) == ("Renamed", active)


async def test_a_servicenow_setup_without_an_activation_schedules_nothing(db):
    project_id, admin = await _workspace(db)
    payload = {"connection_id": "default", **SCHEDULE}
    row = await put_intake(db, project_id=project_id, payload=payload, user=admin)
    assert row.is_active is False
    scheduled = await _scheduled(db, row.id)
    assert scheduled and not any(scheduled)


async def test_an_explicit_servicenow_activation_schedules_and_survives_a_later_save(db):
    project_id, admin = await _workspace(db)
    payload = {"connection_id": "default", **SCHEDULE}
    row = await put_intake(db, project_id=project_id, payload=payload, user=admin, activate_new=True)
    assert row.is_active is True and all(await _scheduled(db, row.id))
    again = await put_intake(db, project_id=project_id, payload=payload, user=admin)
    assert again.id == row.id and again.is_active is True and all(await _scheduled(db, row.id))
