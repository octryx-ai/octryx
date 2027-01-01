"""A Work row names its source: nothing unnamed becomes Jira or native, and native creation needs no adapter."""

from __future__ import annotations

import uuid

import pytest
from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.models import Project, Scheduler, Task, User, UserProject, WorkItem, WorkItemSyncConfig
from app.services.secure_work.intake import registry, setup
from app.services.secure_work.platform_items import create_platform_work_item


@pytest.fixture
def no_adapters():
    with registry.use_registry(registry.SourceRegistry()):
        yield


async def _workspace(db) -> tuple[User, str]:
    admin = (await db.execute(select(User).where(User.username == "admin"))).scalar_one()
    project = Project(name=f"source-{uuid.uuid4().hex[:8]}", config={})
    db.add(project)
    await db.flush()
    db.add(UserProject(user_id=admin.id, project_id=project.id, role="admin"))
    await db.commit()
    return admin, project.id


async def _intake(db, admin: User, project_id: str, **values) -> WorkItemSyncConfig:
    row = WorkItemSyncConfig(**{"name": "Backlog", "project_id": project_id, "source_type": "retired_tracker",
                                "connection_id": "default", "filters_json": {"queue": "A"}, "is_active": True,
                                "created_by": admin.id, **values})
    db.add(row)
    await db.commit()
    return row


async def _refused(db, admin: User, project_id: str, draft: dict, row=None) -> dict:
    with pytest.raises(HTTPException) as refused:
        await setup.save_intake(db, user=admin, project_id=project_id, draft=draft, row=row)
    assert refused.value.status_code == 422
    return refused.value.detail


@pytest.mark.parametrize("model", [WorkItem, WorkItemSyncConfig])
def test_the_model_has_no_default_source(model):
    column = model.__table__.c.source_type
    assert column.default is None and column.server_default is None and column.nullable is False


async def test_a_row_without_a_source_is_refused_by_the_database(db):
    admin, project_id = await _workspace(db)
    for row in (WorkItem(project_id=project_id, source_key="X-1", title="unclear"),
                WorkItemSyncConfig(project_id=project_id, name="unclear", created_by=admin.id)):
        with pytest.raises(IntegrityError):
            async with db.begin_nested():
                db.add(row)
                await db.flush()


@pytest.mark.parametrize("draft", [{}, {"source_type": None}, {"source_type": " "}])
async def test_a_draft_without_a_source_is_refused_and_stores_nothing(db, draft):
    admin, project_id = await _workspace(db)
    detail = await _refused(db, admin, project_id, {"name": "Backlog", "connection_id": "default", **draft})
    assert (detail["state"], detail["code"], detail["field"]) == (
        "needs_clarification", "intake_source_required", "source_type")
    stored = select(func.count()).select_from(WorkItemSyncConfig).where(WorkItemSyncConfig.project_id == project_id)
    assert (await db.execute(stored)).scalar() == 0


@pytest.mark.parametrize("source_type", ["platform", "gitlab", ["jira"]])
async def test_a_draft_of_an_unknown_source_is_refused(db, source_type):
    admin, project_id = await _workspace(db)
    detail = await _refused(db, admin, project_id, {"name": "Backlog", "source_type": source_type})
    assert (detail["state"], detail["code"]) == ("invalid_request", registry.CODE_UNKNOWN_SOURCE)


async def test_an_edit_cannot_name_another_source(db):
    admin, project_id = await _workspace(db)
    row = await _intake(db, admin, project_id, source_type="servicenow")
    detail = await _refused(db, admin, project_id, {"name": "Backlog", "source_type": "jira"}, row)
    assert (detail["code"], row.source_type) == ("intake_source_immutable", "servicenow")


async def test_without_adapters_setup_needs_configuration_and_native_work_still_works(db, no_adapters):
    admin, project_id = await _workspace(db)
    detail = await _refused(db, admin, project_id, {"name": "Backlog", "source_type": "jira"})
    assert (detail["state"], detail["code"]) == ("needs_configuration", registry.CODE_UNKNOWN_SOURCE)
    epic = await create_platform_work_item(db, current_user=admin, project_id=project_id, title="E", issue_type="epic")
    task = await create_platform_work_item(db, current_user=admin, project_id=project_id, title="T",
                                           epic_key=epic.source_key)
    for item in (epic, task):
        assert (item.source_type, item.source_instance, item.sync_state) == ("platform", "platform", "platform_native")
        assert item.sync_config_id is None and item.source_id is None and item.source_url is None


async def test_an_external_epic_is_not_adopted_by_a_native_task(db):
    admin, project_id = await _workspace(db)
    key = f"EXT-{uuid.uuid4().hex[:6]}"
    db.add(WorkItem(project_id=project_id, source_type="jira", source_key=key, title="E", issue_type="epic"))
    await db.commit()
    with pytest.raises(HTTPException) as refused:
        await create_platform_work_item(db, current_user=admin, project_id=project_id, title="T", epic_key=key)
    assert refused.value.status_code == 422


async def test_an_intake_whose_adapter_is_gone_stays_readable_and_can_be_disabled(db):
    admin, project_id = await _workspace(db)
    row = await _intake(db, admin, project_id, sync_options_json={"sync_mode": "execute"})
    task, other = (Task(dispatch_binding="task_definition", name=name, task_type=registry.GENERIC_SYNC_TASK_TYPE,
                        config={"sync_config_id": config_id}, owner_id=admin.id, project_id=project_id)
                   for name, config_id in (("own", row.id), ("other", "another-intake")))
    db.add_all([task, other])
    await db.flush()
    scheduler = Scheduler(name="own", task_id=task.id, owner_id=admin.id, cron_expression="* * * * *", is_active=True)
    db.add(scheduler)
    await db.commit()
    await setup.set_intake_active(db, user=admin, row=row, active=False)
    await db.commit()
    assert (task.is_active, scheduler.is_active, other.is_active) == (False, False, True)
    draft = setup.draft_of(row)
    assert (draft["is_active"], draft["source_type"], draft["source_available"]) == (False, "retired_tracker", False)
    assert draft["how"]["sync_mode"] == "execute" and row.filters_json == {"queue": "A"}


async def test_an_intake_whose_adapter_is_gone_cannot_be_enabled(db):
    admin, project_id = await _workspace(db)
    row = await _intake(db, admin, project_id, is_active=False)
    with pytest.raises(HTTPException) as refused:
        await setup.set_intake_active(db, user=admin, row=row, active=True)
    assert refused.value.detail["code"] == registry.CODE_UNKNOWN_SOURCE and row.is_active is False
