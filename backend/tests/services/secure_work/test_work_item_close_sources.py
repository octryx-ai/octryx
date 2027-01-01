"""Close depends on the registered source's capability and the intake's activation, never on a provider name."""

from __future__ import annotations

import ast
import inspect
import uuid
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy import select

import app.services.secure_work.work_item_close as close_module
from app.models import AuditLog, Project, User, WorkItem, WorkItemStateEvent, WorkItemSyncConfig
from app.models import WorkItemWorkflowDefinition as Workflow
from app.services.secure_work.intake import registry

SYNCED = {"sync_back": True}
NAMED = {"sync_back": True, "source_status": "Closed"}


@pytest.fixture
def sources(monkeypatch):
    installed: dict[str, SimpleNamespace] = {}
    monkeypatch.setattr(registry, "source_for", installed.get)
    monkeypatch.setattr(registry, "entry_of", installed.get)

    def add(name: str, **capabilities) -> str:
        installed[name] = SimpleNamespace(source_type=name, **capabilities)
        return name

    return add


@pytest.fixture
def transitions(monkeypatch):
    calls: list[dict] = []

    async def fake(db, **kwargs):
        calls.append(kwargs)
        return {"event": {"id": "event"}, "preview": {"jira_sync_preview": {"execution": {
            "transition_id": "7", "transition_name": "Finish", "resulting_status": "Closed"}}}}

    monkeypatch.setattr(close_module, "transition_work_item", fake)
    return calls


async def _world(db, source_type, *, mapping=SYNCED, active=True, mode="execute", state="review", workflow=True):
    admin = (await db.execute(select(User).where(User.username == "admin"))).scalar_one()
    project = Project(name=f"close-{uuid.uuid4().hex[:8]}", config={})
    db.add(project)
    await db.flush()
    config = None
    if active is not None:
        config = WorkItemSyncConfig(name="intake", project_id=project.id, source_type=source_type, is_active=active,
                                    sync_options_json={"sync_mode": mode}, created_by=admin.id)
        db.add(config)
    if workflow:
        db.add(Workflow(name="flow", project_id=project.id, states_json=[], is_default=True, is_active=True,
                        mappings_json={"done": mapping}, sync_policy_json={"sync_mode": "execute"},
                        created_by=admin.id))
    await db.flush()
    item = WorkItem(project_id=project.id, sync_config_id=config.id if config else None, source_type=source_type,
                    source_instance="default", source_key=f"EXT-{uuid.uuid4().hex[:6]}", title="t",
                    work_state=state, sync_state="imported")
    db.add(item)
    await db.commit()
    return admin, item


async def _close(db, admin, item):
    return await close_module.close_work_item(db, work_item_id=item.id, current_user=admin, payload={})


async def test_a_source_closing_by_category_needs_no_provider_name(db, sources, transitions):
    admin, item = await _world(db, sources("tracker_x", close_by_category=True))
    preview = await close_module.close_preview(db, item)
    assert (preview["close_mode"], preview["write_back_reason"]) == ("source_transition", None)
    result = await _close(db, admin, item)
    assert result["mode"] == "source_transition" and len(transitions) == 1
    assert result["source_sync"] == result["jira"]
    assert result["source_sync"]["transition_name"] == "Finish"


@pytest.mark.parametrize(("mapping", "reason"), [(SYNCED, "done_mapping_not_synced"), (NAMED, None)])
async def test_a_driver_without_categories_needs_a_named_status(db, sources, mapping, reason):
    _, item = await _world(db, sources("tracker_x", state_sync_driver=object()), mapping=mapping)
    assert (await close_module.close_preview(db, item))["write_back_reason"] == reason


async def test_a_source_without_write_back_closes_locally(db, sources, transitions):
    admin, item = await _world(db, sources("tracker_x"))
    result = await _close(db, admin, item)
    assert (result["mode"], result["work_state"]) == ("local_only", "done")
    assert result["write_back"] == {"enabled": False, "reason": "not_a_jira_item"}
    assert result["write_back_code"] == "source_write_back_unsupported"
    assert result["jira"] is None and result["source_sync"] is None and transitions == []


async def test_an_installed_adapter_never_writes_for_a_deactivated_intake(db, sources, transitions):
    admin, item = await _world(db, sources("tracker_x", close_by_category=True), active=False)
    result = await _close(db, admin, item)
    assert (result["mode"], result["write_back"]["reason"]) == ("local_only", "source_integration_inactive")
    assert transitions == []


@pytest.mark.parametrize("workflow", [True, False])
@pytest.mark.parametrize("mode", ["execute", "dry_run_only"])
async def test_a_missing_source_refuses_instead_of_closing(db, transitions, workflow, mode):
    admin, item = await _world(db, "tracker_gone", workflow=workflow, mode=mode)
    preview = await close_module.close_preview(db, item)
    assert (preview["close_mode"], preview["write_back_reason"]) == ("unavailable", "source_unavailable")
    with pytest.raises(HTTPException) as refused:
        await _close(db, admin, item)
    assert refused.value.status_code == 409
    detail = refused.value.detail
    assert (detail["closed"], detail["code"], detail["state"]) == (False, "source_unavailable", "needs_configuration")
    await db.refresh(item)
    assert item.work_state == "review" and transitions == []
    closed = select(AuditLog).where(AuditLog.resource_id == item.id, AuditLog.action == close_module.AUDIT_CLOSED)
    assert (await db.execute(closed)).scalars().all() == []
    refusals = select(AuditLog).where(AuditLog.resource_id == item.id,
                                      AuditLog.action == "secure_work.transition_refused")
    assert len((await db.execute(refusals)).scalars().all()) == 1


async def test_a_missing_source_leaves_a_closed_item_closed(db, transitions):
    admin, item = await _world(db, "tracker_gone", state="done")
    assert (await _close(db, admin, item))["mode"] == "already_closed"
    assert transitions == []


@pytest.mark.parametrize("workflow", [True, False])
async def test_a_native_item_closes_locally_without_any_adapter(db, sources, transitions, workflow):
    admin, item = await _world(db, "platform", active=None, workflow=workflow)
    result = await _close(db, admin, item)
    assert (result["mode"], result["work_state"]) == ("local_only", "done")
    assert (result["write_back"]["reason"], result["write_back_code"]) == ("not_a_jira_item", "native_item")
    event = (await db.execute(select(WorkItemStateEvent).where(
        WorkItemStateEvent.work_item_id == item.id))).scalar_one()
    assert (event.source, event.to_state) == ("close_action", "done") and transitions == []


def test_the_close_action_imports_no_provider():
    tree = ast.parse(inspect.getsource(close_module))
    modules = {node.module or "" for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)}
    assert not [name for name in modules if name.split(".")[0] in {"jira", "servicenow", "custom_rest"}]


def test_the_neutral_states_match_what_the_existing_source_sync_uses():
    from app.services.secure_work import work_item_states
    from app.services.secure_work.jira import jira_item_upsert

    assert jira_item_upsert.CLOSED_STATE == work_item_states.CLOSED_STATE
    assert jira_item_upsert.TERMINAL_STATES == work_item_states.TERMINAL_STATES
