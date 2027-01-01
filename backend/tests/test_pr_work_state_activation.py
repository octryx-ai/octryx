"""A pull request moves the tracker's issue only through an active, executing Work intake and an installed adapter."""

from __future__ import annotations

import sys
import uuid
from types import SimpleNamespace

import pytest

from app.models import WorkItemSyncConfig
from app.models.runtime.secure_work import WorkItem
from app.services.secure_work.intake.registry import SourceRegistry, use_registry
from app.services.workflow_runs.platform import pr_work_state
from tests.agent_definition_revision_fixtures import make_project
from tests.phased_workflow_fixtures import admin_user
from tests.test_run_moves_jira_item import WITH_REVIEW, _fake_jira

pytestmark = pytest.mark.asyncio

ADAPTER = "app.services.secure_work.jira.jira_default_states"
EXECUTE = {"sync_mode": "execute"}


async def _move(db, monkeypatch, *, options=None, active=True, bound=True, source_type="jira"):
    admin, project = await admin_user(db), await make_project(db)
    intake = WorkItemSyncConfig(name="Intake", project_id=project.id, source_type="jira", source_instance="t",
                                is_active=active, sync_options_json=options or {}, created_by=admin.id)
    db.add(intake)
    await db.flush()
    item = WorkItem(source_type=source_type, source_instance="t", source_key=f"CHEF-{uuid.uuid4().int % 90000}",
                    title="Story", work_state="intake", project_id=project.id, issue_type="story",
                    sync_config_id=intake.id if bound else None)
    db.add(item)
    await db.commit()
    events = []
    monkeypatch.setattr(pr_work_state, "record_event", lambda _db, _run, _kind, detail: events.append(detail))
    run = SimpleNamespace(title="r", requested_by=admin.id, project_id=item.project_id)
    result = await pr_work_state.move_item(db, run, item, admin, "review", "PR open")
    [event] = events
    return result, event, item


async def test_an_active_executing_intake_moves_the_issue(db, monkeypatch):
    calls = _fake_jira(monkeypatch, WITH_REVIEW)
    result, event, item = await _move(db, monkeypatch, options=EXECUTE)
    assert (result["status"], item.work_state, event["jira"]["status"]) == ("applied", "review", "executed")
    assert [method for method, _path, _body in calls] == ["GET", "POST"]


@pytest.mark.parametrize(("setup", "reason"), [
    ({"active": False, "options": EXECUTE}, "work_intake_inactive"),
    ({"bound": False, "options": EXECUTE}, "work_binding_missing"),
    ({"options": {"sync_mode": "dry_run_only"}}, "work_write_back_disabled"),
    ({}, "work_write_back_disabled"),
])
async def test_without_activation_only_the_board_moves(db, monkeypatch, setup, reason):
    calls = _fake_jira(monkeypatch, WITH_REVIEW)
    result, event, item = await _move(db, monkeypatch, **setup)
    assert (result["jira"]["status"], event["jira"]["status"]) == (reason, reason)
    assert (calls, item.work_state) == ([], "review")


async def test_without_the_adapter_the_run_goes_on_and_says_why(db, monkeypatch):
    monkeypatch.setitem(sys.modules, ADAPTER, None)
    with use_registry(SourceRegistry()):
        result, event, item = await _move(db, monkeypatch, options=EXECUTE)
    assert (result["status"], event["reason"], item.work_state) == ("skipped", "work_adapter_missing", "intake")


async def test_a_platform_item_moves_without_the_adapter(db, monkeypatch):
    monkeypatch.setitem(sys.modules, ADAPTER, None)
    with use_registry(SourceRegistry()):
        result, _event, item = await _move(db, monkeypatch, source_type="platform", bound=False)
    assert (result["status"], result["mode"], item.work_state) == ("applied", "platform_default_states", "review")


async def test_escaped_defect_candidates_need_no_provider_module(monkeypatch):
    from app.services.workflow_runs.bugs.escaped import candidate_keys

    monkeypatch.setitem(sys.modules, "app.services.secure_work.jira.jira_scope", None)
    links = [{"outwardIssue": {"key": "OPS-1"}}, {"inwardIssue": {"key": "OPS-2"}}, {"outwardIssue": "x"}, "x", {}]
    item = WorkItem(source_type="jira", source_key="OPS-9", parent_key="OPS-3", title="Since OPS-4",
                    description="see OPS-9", linked_issues_json=links)
    assert candidate_keys(item) == ["OPS-1", "OPS-2", "OPS-3", "OPS-4"]
