"""An external Work write needs the item's own active intake at the moment it is sent, not only at its preview."""

from __future__ import annotations

import uuid
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy import select, update

from app.models import Project, User, WorkExternalAction, WorkItem, WorkItemSyncConfig, WorkItemWorkflowDefinition
from app.services.secure_work.action_transport import release_before_io, send_effect
from app.services.secure_work.external_actions import run_tracker_action
from app.services.secure_work.sync_policy import executes, load_item_intake

EXECUTE = {"sync_mode": "execute"}
DRY_RUN = {"sync_mode": "dry_run_only"}


async def _world(db, *, options=None, policy=None, **item_fields) -> SimpleNamespace:
    admin = await db.scalar(select(User).where(User.username == "admin"))
    project = Project(name=f"act-{uuid.uuid4().hex[:8]}", config={})
    db.add(project)
    await db.flush()
    config = WorkItemSyncConfig(name="intake", project_id=project.id, source_type="jira", source_instance="desk",
                                is_active=True,
                                sync_options_json=EXECUTE if options is None else options, created_by=admin.id)
    workflow = WorkItemWorkflowDefinition(name="flow", project_id=project.id, states_json=[], is_active=True,
                                          mappings_json={}, sync_policy_json=policy or EXECUTE, created_by=admin.id)
    db.add_all([config, workflow])
    await db.flush()
    fields = {"project_id": project.id, "sync_config_id": config.id, "source_type": "jira",
              "source_instance": "desk", **item_fields}
    item = WorkItem(source_key=f"T-{uuid.uuid4().hex[:6]}", title="t", work_state="intake", **fields)
    db.add(item)
    await db.commit()
    return SimpleNamespace(admin=admin, project=project, config=config, workflow=workflow, item=item, sent=[])


async def _apply(db, world, driver=None, *, workflow=None, item=None):
    async def accepted():
        world.sent.append("sent")
        return SimpleNamespace(status_code=204)

    async def send(own, **_):
        await release_before_io(own)
        await send_effect(own, "transition", accepted)
        return {"executed": True, "resulting_status": "Done"}

    return await run_tracker_action(
        db, driver=driver or send, item=item or world.item, workflow=workflow or world.workflow, preview={
            "from_state": "intake", "to_state": "done", "applied_by": {"user_id": world.admin.id},
            "jira_sync_preview": {"effects_hash": "h"}})


async def _refused(db, world, **kwargs) -> dict:
    with pytest.raises(HTTPException) as refused:
        await _apply(db, world, **kwargs)
    assert refused.value.status_code == 409
    return refused.value.detail


async def _change(db, model, row_id, **values):
    # Another process: the caller's session keeps its stale rows.
    await db.execute(update(model).where(model.id == row_id).values(**values)
                     .execution_options(synchronize_session=False))
    await db.commit()


async def _roll_back(db, world):
    await db.rollback()
    for row in (world.item, world.workflow, world.config, world.admin):
        await db.refresh(row)


async def _actions(db):
    return list(await db.scalars(select(WorkExternalAction).execution_options(populate_existing=True)))


async def test_an_active_matching_intake_writes(db):
    world = await _world(db)
    assert (await _apply(db, world))["executed"] is True
    assert world.sent == ["sent"]


async def test_a_deactivation_after_the_preview_stops_the_write_despite_a_stale_session(db):
    world = await _world(db)
    await load_item_intake(db, world.item)
    assert executes(world.workflow.sync_policy_json, world.item) is True
    await _change(db, WorkItemSyncConfig, world.config.id, is_active=False)
    assert world.config.is_active is True, "the caller still holds the row it previewed with"
    assert (await _refused(db, world))["code"] == "work_intake_inactive"
    assert world.sent == [] and await _actions(db) == []
    await load_item_intake(db, world.item)
    assert executes(world.workflow.sync_policy_json, world.item) is False


@pytest.mark.parametrize(("values", "code"), [
    ({"is_active": False}, "work_intake_inactive"),
    ({"sync_options_json": DRY_RUN}, "work_write_back_disabled"),
])
async def test_a_queued_write_is_checked_again_directly_before_it_is_sent(db, values, code):
    world = await _world(db)

    async def accepted():
        world.sent.append("sent")
        return SimpleNamespace(status_code=204)

    async def queued(own, **_):
        await own.get(WorkItemSyncConfig, world.config.id)
        await own.commit()
        await _change(own, WorkItemSyncConfig, world.config.id, **values)
        await send_effect(own, "transition", accepted)
        return {"executed": True}

    assert (await _refused(db, world, driver=queued))["code"] == code
    assert world.sent == []
    [action] = await _actions(db)
    assert (action.state, action.active_item_id) == ("not_sent", None)


async def test_a_deactivation_between_two_effects_keeps_the_evidence_of_the_first(db):
    world = await _world(db)

    async def accepted():
        world.sent.append("sent")
        return SimpleNamespace(status_code=204)

    async def two_effects(own, **_):
        await send_effect(own, "transition", accepted)
        await _change(own, WorkItemSyncConfig, world.config.id, is_active=False)
        await send_effect(own, "comment", accepted)

    assert (await _refused(db, world, driver=two_effects))["code"] == "work_intake_inactive"
    [action] = await _actions(db)
    assert (action.state, action.receipt["steps"]) == ("uncertain", {"transition": "accepted"})
    assert world.sent == ["sent"]


async def test_a_confirmed_receipt_is_replayed_after_deactivation_without_a_second_write(db):
    world = await _world(db)
    await _apply(db, world)
    await _roll_back(db, world)
    await _change(db, WorkItemSyncConfig, world.config.id, is_active=False)
    replayed = await _apply(db, world)
    assert replayed["executed"] is True and world.sent == ["sent"]
    await db.commit()
    [action] = await _actions(db)
    assert action.state == "completed"


async def test_a_receipt_whose_transition_landed_locally_does_not_block_the_item(db):
    world = await _world(db)
    await _apply(db, world)
    await _roll_back(db, world)
    # While the intake was off, the same transition was applied locally.
    await _change(db, WorkItem, world.item.id, work_state="done")
    with pytest.raises(HTTPException) as refused:
        await run_tracker_action(db, driver=None, item=world.item, workflow=world.workflow, preview={
            "from_state": "done", "to_state": "done", "applied_by": {"user_id": world.admin.id},
            "jira_sync_preview": {"effects_hash": "h2"}})
    assert refused.value.detail["code"] == "external_action_completed"

    async def again(own, **_):
        return {"executed": True}

    result = await run_tracker_action(db, driver=again, item=world.item, workflow=world.workflow, preview={
        "from_state": "done", "to_state": "review", "applied_by": {"user_id": world.admin.id},
        "jira_sync_preview": {"effects_hash": "h3"}})
    assert result["executed"] is True
    await db.commit()
    assert sorted(action.state for action in await _actions(db)) == ["completed", "completed"]


@pytest.mark.parametrize(("fields", "code"), [
    ({"sync_config_id": None}, "work_binding_missing"),
    ({"source_instance": "other"}, "work_binding_mismatch"),
    ({"source_type": "servicenow"}, "work_binding_mismatch"),
    ({"source_type": "not_installed"}, "work_adapter_missing"),
    ({"source_type": "platform"}, "work_item_native"),
    ({"project_id": None}, "work_binding_mismatch"),
])
async def test_an_item_without_its_own_matching_intake_never_writes(db, fields, code):
    world = await _world(db, **fields)
    await load_item_intake(db, world.item)
    assert executes(EXECUTE, world.item) is False
    assert (await _refused(db, world))["code"] == code
    assert world.sent == []


async def test_an_intake_of_another_workspace_never_writes(db):
    world, other = await _world(db), await _world(db)
    await _change(db, WorkItem, world.item.id, sync_config_id=other.config.id)
    assert (await _refused(db, world))["code"] == "work_binding_mismatch"


@pytest.mark.parametrize(("options", "policy", "writes"), [
    ({}, EXECUTE, True), ({}, DRY_RUN, False), (DRY_RUN, EXECUTE, False), (EXECUTE, DRY_RUN, True),
])
async def test_the_stored_write_policy_decides_at_dispatch(db, options, policy, writes):
    world = await _world(db, options=options, policy=policy)
    if writes:
        assert (await _apply(db, world))["executed"] is True
    else:
        assert (await _refused(db, world))["code"] == "work_write_back_disabled"


async def test_objects_the_caller_made_up_do_not_replace_the_stored_state(db):
    world = await _world(db, options={}, policy=DRY_RUN)
    fake_config = SimpleNamespace(is_active=True, project_id=world.project.id, source_type="jira",
                                  source_instance="desk", sync_options_json=EXECUTE)
    fake_item = SimpleNamespace(id=world.item.id, project_id=world.project.id, source_type="jira",
                                source_instance="desk", source_key="T-1", source_id=None,
                                sync_config_id=world.config.id, sync_config=fake_config)
    fake_workflow = SimpleNamespace(id=world.workflow.id, sync_policy_json=EXECUTE)
    detail = await _refused(db, world, item=fake_item, workflow=fake_workflow)
    assert detail["code"] == "work_write_back_disabled"
    assert executes(EXECUTE, SimpleNamespace(source_type="jira")) is False


async def test_a_move_without_a_workflow_stays_local_unless_the_intake_itself_writes_back(db):
    mode = SimpleNamespace(id="default_status_category")
    importing = await _world(db, options={})
    assert await _apply(db, importing, workflow=mode) == {"status": "work_write_back_disabled"}
    assert importing.sent == []
    writing = await _world(db)
    assert (await _apply(db, writing, workflow=mode))["executed"] is True


@pytest.mark.parametrize("change", ["inactive", "other_workspace"])
async def test_an_enabled_intake_cannot_override_a_revoked_workflow(db, change):
    world = await _world(db)
    update_values = {"is_active": False}
    if change == "other_workspace":
        other = await _world(db)
        update_values = {"project_id": other.project.id}
    await _change(db, WorkItemWorkflowDefinition, world.workflow.id, **update_values)
    assert (await _refused(db, world))["code"] == "work_write_back_disabled"
    assert not world.sent
