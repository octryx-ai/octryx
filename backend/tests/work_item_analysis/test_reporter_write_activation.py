"""A reporter comment needs the item's Work intake active and executing at the moment it is sent."""

from __future__ import annotations

import uuid

import httpx
import pytest
from sqlalchemy import update

from app.models import WorkItemSyncConfig
from app.models.runtime.secure_work import WorkItemWorkflowDefinition
from app.services.secure_work.intake.registry import SourceRegistry, use_registry
from app.services.work_item_analysis import reporter_questions
from tests.work_item_analysis.test_reporter_questions import Jira, _ask, _setup

pytestmark = pytest.mark.asyncio

USERS = [{"accountId": "a1", "displayName": "Rita Reporter"}]


async def _bind(db, env, *, active=True, mode=None, source_type="jira") -> None:
    row = WorkItemSyncConfig(id=str(uuid.uuid4()), name="Intake", project_id=env.workspace_id,
                             source_type=source_type, source_instance=env.item.source_instance, is_active=active,
                             created_by=env.user.id,
                             sync_options_json={"sync_mode": mode} if mode else {})
    db.add(row)
    await db.flush()
    env.item.sync_config_id = row.id
    await db.commit()


@pytest.mark.parametrize(("binding", "reason"), [
    ({"active": False}, "work_intake_inactive"),
    ({"source_type": "servicenow"}, "work_binding_mismatch"),
    ({"mode": "dry_run_only"}, "jira_write_back_disabled"),
])
async def test_an_inactive_or_foreign_intake_never_writes(db, monkeypatch, binding, reason):
    env, row, jira = await _setup(db, monkeypatch)
    await _bind(db, env, **binding)
    assert await _ask(db, env, row) == {"state": "skipped", "reason": reason}
    assert jira.requests == []


async def test_an_item_without_an_intake_never_writes(db, monkeypatch):
    env, row, jira = await _setup(db, monkeypatch)
    env.item.sync_config_id = None
    await db.commit()
    assert await _ask(db, env, row) == {"state": "skipped", "reason": "work_binding_missing"}
    assert jira.requests == []


async def test_the_intakes_own_execute_mode_wins_over_the_workflow(db, monkeypatch):
    env, row, jira = await _setup(db, monkeypatch, sync_mode="dry_run_only")
    await _bind(db, env, mode="execute")
    assert (await _ask(db, env, row))["state"] == "posted"
    assert len(jira.comments()) == 1


@pytest.mark.parametrize(("model", "values", "reason"), [
    (WorkItemSyncConfig, {"is_active": False}, "work_intake_inactive"),
    (WorkItemSyncConfig, {"sync_options_json": {"sync_mode": "dry_run_only"}}, "jira_write_back_disabled"),
    (WorkItemWorkflowDefinition, {"sync_policy_json": {"sync_mode": "dry_run_only"}}, "jira_write_back_disabled"),
])
async def test_a_withdrawal_during_the_reporter_lookup_stops_the_comment(db, monkeypatch, model, values, reason):
    env, row, jira = await _setup(db, monkeypatch, jira=Jira(users=USERS))
    await _bind(db, env)
    env.item.reporter = None
    env.item.source_fields_json = {"people": {"reporter": {"display": "Rita Reporter"}}}
    search = reporter_questions._search_user

    async def withdrawn_meanwhile(*args):
        found = await search(*args)
        # Past the session's loaded rows, as another process would change them.
        await db.execute(update(model).where(model.project_id == env.workspace_id).values(**values)
                         .execution_options(synchronize_session=False))
        return found

    monkeypatch.setattr(reporter_questions, "_search_user", withdrawn_meanwhile)
    assert await _ask(db, env, row) == {"state": "skipped", "reason": reason}
    assert len(jira.requests) == 1 and jira.comments() == []


async def test_a_connection_replaced_during_the_lookup_stops_the_comment(db, monkeypatch):
    from app.services.project import service as project_service
    from tests.work_item_analysis.test_reporter_questions import CLOUD

    env, row, jira = await _setup(db, monkeypatch, jira=Jira(users=USERS))
    await _bind(db, env)
    env.item.reporter = None
    env.item.source_fields_json = {"people": {"reporter": {"display": "Rita Reporter"}}}
    search = reporter_questions._search_user

    async def moved(_project_id, _db):
        return {**CLOUD, "jira_url": "https://other.atlassian.net"}

    async def replaced_meanwhile(*args):
        found = await search(*args)
        monkeypatch.setattr(project_service, "get_project_config", moved)
        return found

    monkeypatch.setattr(reporter_questions, "_search_user", replaced_meanwhile)
    assert await _ask(db, env, row) == {"state": "skipped", "reason": "connection_changed"}
    assert jira.comments() == []


async def test_without_the_jira_adapter_the_comment_is_refused(db, monkeypatch):
    env, row, jira = await _setup(db, monkeypatch)
    with use_registry(SourceRegistry()):
        assert await _ask(db, env, row) == {"state": "skipped", "reason": "work_adapter_missing"}
    assert jira.requests == []


async def test_an_unreachable_jira_is_recorded(db, monkeypatch):
    env, row, _jira = await _setup(db, monkeypatch)
    await _bind(db, env)

    def down(request):
        raise httpx.ConnectError("down", request=request)

    monkeypatch.setattr(reporter_questions, "egress_transport", lambda *_a, **_k: httpx.MockTransport(down))
    assert await _ask(db, env, row) == {"state": "failed", "reason": "jira_unreachable"}
