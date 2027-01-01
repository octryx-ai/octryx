"""Transition preview and write-back work through adapter capabilities, for any source or none."""

from __future__ import annotations

import ast
import importlib
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.models import (
    Project,
    User,
    WorkExternalAction,
    WorkItem,
    WorkItemSyncConfig,
    WorkItemWorkflowDefinition,
)
from app.services.secure_work import tracker_drivers, workflow_mapping
from app.services.secure_work.intake import registry
from app.services.secure_work.jira.intake_source import SOURCE as JIRA

PACKAGE = "app.services.secure_work"
GENERIC = ("tracker_drivers", "transition_preview", "workflow_mapping", "transition_outcome",
           "source_write_back", "transition_draft", "workflow_states")
MAPPING = {"done": {"source_status": "Closed", "sync_back": True}, "review": {"source_status": "Review"}}


class Adapter:
    source_type = "acme"
    label = "Acme"
    unattended_write_back = False

    def __init__(self):
        self.calls, self.check_result, self.wants = [], None, True

    async def state_sync_driver(self, db, *, item, workflow, preview):
        self.calls.append("write")
        assert preview["source_sync_preview"]["target_status"] == "Closed"
        return {"executed": True, "resulting_status": "Closed"}

    def will_write(self, item, workflow, sync_preview):
        return self.wants

    def write_effects(self, item, preview):
        return [{"kind": "status", "value": preview["source_sync_preview"]["target_status"]}]

    async def check_transition(self, db, *, item, preview):
        self.calls.append("check")
        return self.check_result


@pytest.fixture
def sources(monkeypatch):
    known: dict[str, object] = {}
    monkeypatch.setattr(registry, "source_for", lambda kind: known.get(str(kind or "").strip().lower()))
    monkeypatch.setattr(registry, "entry_of", lambda kind: known.get(str(kind or "").strip().lower()))
    return known


@pytest.fixture
async def world(db):
    admin = await db.scalar(select(User).where(User.username == "admin"))
    project = await db.scalar(select(Project.id).where(Project.name == "acme-orders"))

    async def make(source_type, mode="execute"):
        workflow = WorkItemWorkflowDefinition(name="Flow", states_json=[], is_active=True, created_by=admin.id,
                                              mappings_json=MAPPING, sync_policy_json={"sync_mode": mode})
        intake = WorkItemSyncConfig(name="Intake", project_id=project, source_type=source_type, source_instance="t",
                                    is_active=True, created_by=admin.id)
        db.add_all([workflow, intake])
        await db.flush()
        item = WorkItem(source_type=source_type, source_instance="t", source_key=f"T-{uuid.uuid4().hex[:6]}",
                        title="T", work_state="intake", project_id=project,
                        sync_config_id=None if source_type == "platform" else intake.id)
        db.add(item)
        await db.commit()
        args = {"workflow_id": workflow.id, "work_item_id": item.id}

        async def dry_run(to_state="done", **payload):
            return await workflow_mapping.dry_run_work_item_transition(
                db, **args, current_user=admin, payload={"to_state": to_state, **payload})

        async def apply(to_state="done", *, person=True, **payload):
            return await workflow_mapping.transition_work_item(
                db, **args, current_user=admin, payload={"to_state": to_state, **payload},
                bind_preview=False, by_person=person)

        return SimpleNamespace(item=item, workflow=workflow, dry_run=dry_run, apply=apply)

    return make


@pytest.mark.parametrize("name", GENERIC)
def test_generic_transition_code_imports_no_provider(name):
    tree = ast.parse(Path(importlib.import_module(f"{PACKAGE}.{name}").__file__).read_text(encoding="utf-8"))
    imported = [node.module or "" for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)]
    assert not [module for module in imported if any(p in module for p in ("jira", "servicenow", "custom_rest"))]


async def test_a_native_item_moves_without_any_installed_provider(world, sources):
    flow = await world("platform")
    preview = (await flow.dry_run())["preview"]
    assert preview["valid"] and preview["source_sync_preview"]["will_mutate_source"] is False
    assert preview["jira_sync_preview"]["effects"] == []
    applied = await flow.apply()
    assert applied["work_state"] == "done" and "execution" not in applied["preview"]["source_sync_preview"]


async def test_an_absent_adapter_is_reported_and_the_state_still_applies(world, sources):
    applied = await (await world("acme")).apply()
    sync = applied["preview"]["source_sync_preview"]
    assert (sync["mode"], sync["will_mutate_source"], applied["work_state"]) == ("no_driver", False, "done")


async def test_an_adapter_previews_and_writes_through_the_neutral_contract(world, sources, db):
    adapter = sources["acme"] = Adapter()
    flow = await world("acme")
    sync = (await flow.dry_run())["preview"]["source_sync_preview"]
    assert sync["will_mutate_source"] is True and sync["effects"] == [{"kind": "status", "value": "Closed"}]
    assert adapter.calls == ["check"]
    applied = await flow.apply()
    assert applied["preview"]["jira_sync_preview"]["will_mutate_jira"] is True, "the stored key stays"
    assert adapter.calls == ["check", "check", "write"] and flow.item.source_status == "Closed"
    receipt = await db.scalar(select(WorkExternalAction).where(WorkExternalAction.work_item_id == flow.item.id))
    assert (receipt.target, receipt.state) == ("acme", "completed")


@pytest.mark.parametrize(("mode", "to_state"), [("dry_run_only", "done"), ("execute", "review")])
async def test_an_adapter_cannot_write_without_both_opt_ins(world, sources, mode, to_state):
    adapter = sources["acme"] = Adapter()
    flow = await world("acme", mode)
    assert (await flow.dry_run(to_state))["preview"]["source_sync_preview"]["will_mutate_source"] is False
    assert (await flow.apply(to_state))["work_state"] == to_state
    assert adapter.calls == []


async def test_an_unattended_transition_is_only_proposed_unless_the_adapter_allows_it(world, sources):
    adapter = sources["acme"] = Adapter()
    execution = (await (await world("acme")).apply(person=False))["preview"]["source_sync_preview"]["execution"]
    assert (execution["status"], execution["executed"]) == ("proposed", False) and "write" not in adapter.calls
    adapter.unattended_write_back = True
    await (await world("acme")).apply(person=False)
    assert adapter.calls[-1] == "write"


async def test_a_check_can_block_a_write_but_never_enable_one(world, sources):
    adapter = sources["acme"] = Adapter()
    adapter.check_result = {"will_mutate_source": False, "blocked_reason": "scope_not_allowed"}
    sync = (await (await world("acme")).dry_run())["preview"]["source_sync_preview"]
    assert (sync["will_mutate_source"], sync["blocked_reason"], sync["effects"]) == (False, "scope_not_allowed", [])
    adapter.wants, adapter.check_result = False, {"will_mutate_source": True}
    assert (await (await world("acme")).dry_run())["preview"]["source_sync_preview"]["will_mutate_source"] is False


@pytest.mark.parametrize("key", ["source_updated_at", "source_jira_updated_at"])
async def test_a_changed_source_is_a_conflict_under_either_name(world, sources, db, key):
    sources["acme"] = Adapter()
    flow = await world("acme")
    flow.item.last_source_updated_at = flow.item.created_at
    await db.commit()
    conflict = (await flow.dry_run(**{key: "2999-01-01T00:00:00Z"}))["preview"]["conflict"]
    assert conflict["has_conflict"] and conflict["source_updated_at"] == conflict["source_jira_updated_at"]
    with pytest.raises(HTTPException) as refused:
        await flow.apply(**{key: "2999-01-01T00:00:00Z"})
    assert refused.value.status_code == 409 and refused.value.detail.startswith("Acme changed")


def test_the_jira_adapter_declares_its_whole_write_back():
    for name in ("state_sync_driver", "will_write", "write_effects", "check_transition"):
        assert callable(getattr(JIRA, name)), name
    assert JIRA.unattended_write_back is True and JIRA.close_by_category is True
    assert not hasattr(tracker_drivers, "TRACKER_STATE_SYNC_DRIVERS")
