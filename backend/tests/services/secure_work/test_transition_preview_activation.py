"""A preview that may write needs the item's active, matching intake before and after the source answered."""

from __future__ import annotations

import uuid
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy import update

import app.services.secure_work.work_item_close as close_module
from app.models import Project, User, WorkItem, WorkItemSyncConfig, WorkItemWorkflowDefinition
from app.services.secure_work.intake import registry
from app.services.secure_work.sync_policy import load_item_intake
from app.services.secure_work.transition_preview import finish_preview
from tests.phased_workflow_fixtures import admin_user

EXECUTE = {"sync_mode": "execute"}
DRY_RUN = {"sync_mode": "dry_run_only"}
REVOCATIONS = [
    (WorkItemSyncConfig, {"is_active": False}, "work_intake_inactive"),
    (WorkItemSyncConfig, {"sync_options_json": DRY_RUN}, "work_write_back_disabled"),
    (WorkItemSyncConfig, {"source_instance": "elsewhere"}, "work_binding_mismatch"),
    (WorkItemSyncConfig, {"source_type": "tracker_y"}, "work_binding_mismatch"),
    (WorkItemSyncConfig, {"project_id": None}, "work_binding_mismatch"),
    (WorkItem, {"sync_config_id": None}, "work_binding_missing"),
]
IDS = ["deactivated", "import-only", "instance", "provider", "workspace", "unbound"]


class Tracker:
    close_by_category = True

    def __init__(self) -> None:
        self.reads, self.on_read, self.learned = 0, None, {}

    async def check_transition(self, db, *, item, preview):
        self.reads += 1
        if self.on_read:
            await self.on_read()
        return dict(self.learned)

    async def state_sync_driver(self, db, **_):
        raise AssertionError("a preview never writes")

    def will_write(self, item, workflow, sync_preview):
        return True

    def write_effects(self, item, preview):
        return [{"kind": "transition"}]


@pytest.fixture
def tracker(monkeypatch):
    adapter = Tracker()
    installed = {"tracker_x": adapter, "tracker_y": adapter}
    monkeypatch.setattr(registry, "source_for", installed.get)
    monkeypatch.setattr(registry, "entry_of", installed.get)
    return adapter


async def _intake(db, project: Project, admin: User, instance: str) -> WorkItemSyncConfig:
    config = WorkItemSyncConfig(name=instance, project_id=project.id, source_type="tracker_x", is_active=True,
                                source_instance=instance, sync_options_json=EXECUTE, created_by=admin.id)
    db.add(config)
    await db.flush()
    return config


async def _world(db) -> SimpleNamespace:
    admin = await admin_user(db)
    project = Project(name=f"preview-{uuid.uuid4().hex[:8]}", config={})
    db.add(project)
    await db.flush()
    config, other = await _intake(db, project, admin, "desk"), await _intake(db, project, admin, "second")
    workflow = WorkItemWorkflowDefinition(name="flow", project_id=project.id, states_json=[], is_active=True,
                                          is_default=True, mappings_json={"done": {"sync_back": True}},
                                          sync_policy_json=EXECUTE, created_by=admin.id)
    item = WorkItem(project_id=project.id, sync_config_id=config.id, source_type="tracker_x", source_instance="desk",
                    source_key=f"EXT-{uuid.uuid4().hex[:6]}", title="t", work_state="review", sync_state="imported")
    db.add_all([workflow, item])
    await db.commit()
    await load_item_intake(db, item)
    return SimpleNamespace(admin=admin, config=config, other=other, workflow=workflow, item=item)


async def _change(db, world, model, values) -> None:
    # Another process: the caller's session keeps its stale rows.
    row = world.item if model is WorkItem else world.config
    await db.execute(update(model).where(model.id == row.id).values(**values)
                     .execution_options(synchronize_session=False))
    await db.commit()


def _preview(world, *, writes: bool = True) -> dict:
    return {"work_item_id": world.item.id, "from_state": "review", "to_state": "done",
            "jira_sync_preview": {"sync_back": True, "will_mutate_jira": writes}}


async def _finish(db, world, preview) -> None:
    await finish_preview(db, item=world.item, workflow=world.workflow, preview=preview, user=world.admin)


async def _refused(db, world) -> str:
    preview = _preview(world)
    with pytest.raises(HTTPException) as refused:
        await _finish(db, world, preview)
    assert refused.value.status_code == 409
    assert "effects_hash" not in preview["jira_sync_preview"], "a refused preview cannot be confirmed"
    return refused.value.detail["code"]


async def test_an_active_matching_intake_is_previewed(db, tracker):
    world = await _world(db)
    preview = _preview(world)
    await _finish(db, world, preview)
    assert preview["jira_sync_preview"]["effects"] == [{"kind": "transition"}]
    assert preview["jira_sync_preview"]["effects_hash"] and tracker.reads == 1


@pytest.mark.parametrize(("model", "values", "code"), REVOCATIONS, ids=IDS)
async def test_an_activation_lost_before_the_read_sends_no_request(db, tracker, model, values, code):
    world = await _world(db)
    await _change(db, world, model, values)
    assert (await _refused(db, world), tracker.reads) == (code, 0)


@pytest.mark.parametrize(("model", "values", "code"), REVOCATIONS, ids=IDS)
async def test_an_activation_lost_during_the_read_refuses_the_preview(db, tracker, model, values, code):
    world = await _world(db)
    tracker.on_read = lambda: _change(db, world, model, values)
    assert (await _refused(db, world), tracker.reads) == (code, 1)


async def test_a_lost_activation_refuses_even_when_the_source_offers_nothing(db, tracker):
    world = await _world(db)
    tracker.learned = {"will_mutate_source": False}
    tracker.on_read = lambda: _change(db, world, WorkItemSyncConfig, {"is_active": False})
    assert await _refused(db, world) == "work_intake_inactive"


async def test_an_item_bound_to_another_active_intake_during_the_read_is_stale(db, tracker):
    world = await _world(db)
    tracker.on_read = lambda: _change(
        db, world, WorkItem, {"sync_config_id": world.other.id, "source_instance": "second"})
    assert await _refused(db, world) == "preview_stale"


async def test_a_local_preview_needs_no_activation(db, tracker):
    world = await _world(db)
    await _change(db, world, WorkItemSyncConfig, {"is_active": False})
    preview = _preview(world, writes=False)
    await _finish(db, world, preview)
    assert (preview["jira_sync_preview"]["effects"], tracker.reads) == ([], 0)


@pytest.mark.parametrize("workflow", [True, False])
@pytest.mark.parametrize(("values", "code"), [
    ({"sync_config_id": None}, "work_binding_missing"),
    ({"source_instance": "elsewhere"}, "work_binding_mismatch"),
])
async def test_close_names_the_missing_binding_as_why_nothing_is_written(db, tracker, values, code, workflow):
    world = await _world(db)
    await _change(db, world, WorkItem, values)
    world.workflow.is_active = workflow
    await db.commit()
    await db.refresh(world.item)
    result = await close_module.close_work_item(db, work_item_id=world.item.id, current_user=world.admin, payload={})
    assert (result["mode"], result["write_back"]["enabled"], result["write_back_code"]) == ("local_only", False, code)
    assert result["write_back"]["reason"] == ("write_back_disabled" if workflow else "no_workflow")
    assert tracker.reads == 0
