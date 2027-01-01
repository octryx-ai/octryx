"""A remote tracker read holds no transaction, commits nothing of its caller, and is re-checked before any write."""

from __future__ import annotations

import uuid
from types import SimpleNamespace

import httpx
import pytest
from fastapi import HTTPException
from sqlalchemy import func, select, update

from app.db import core as db_core
from app.models import (
    BuiltInToolConfig,
    Project,
    User,
    WorkItem,
    WorkItemStateEvent,
    WorkItemSyncConfig,
    WorkItemSyncRun,
    WorkItemWorkflowDefinition,
)
from app.services.secure_work import workflow_mapping
from app.services.secure_work.jira import jira_connector, jira_state_sync, jira_sync
from app.services.secure_work.servicenow import intake as servicenow_intake
from app.services.secure_work.servicenow import records as servicenow_records
from tests.conftest import shared_test_session_factory as other_session
from tests.services.secure_work.test_incremental_sync import _issue

# Real transactions: the default fixture's outer transaction would always look written to.
pytestmark = pytest.mark.committed_db
BASE = "https://jira.example.com"
OFFERS = {"transitions": [{"id": "5", "name": "Done", "to": {"name": "Done"}}]}


def _login():
    return httpx.Response(200, html="<html>Log in</html>")


@pytest.fixture
async def world(db, monkeypatch):
    admin = (await db.execute(select(User).where(User.username == "admin"))).scalar_one()
    project = Project(name=f"read-{uuid.uuid4().hex[:8]}", config={})
    db.add(project)
    await db.flush()
    connection = {"jira_url": BASE, "jira_auth_mode": "basic", "jira_username": "u", "jira_password": "p"}
    config = WorkItemSyncConfig(name="Desk", project_id=project.id, source_type="jira", connection_id="default",
                                filters_json={"project_keys": ["OCX"]}, created_by=admin.id, is_active=True)
    workflow = WorkItemWorkflowDefinition(
        name="Flow", project_id=project.id, states_json=[], is_active=True, created_by=admin.id,
        mappings_json={"done": {"source_transition": "Done", "sync_back": True}},
        sync_policy_json={"sync_mode": "execute"})
    # Its own intake: the preview needs an active binding, and the sync tests count what ``config`` imported.
    board = WorkItemSyncConfig(name="Board", project_id=project.id, source_type="jira", source_instance="default",
                               connection_id="default", is_active=True, sync_options_json={"sync_mode": "execute"},
                               created_by=admin.id)
    db.add(board)
    await db.flush()
    item = WorkItem(project_id=project.id, sync_config_id=board.id, source_type="jira", source_instance="default",
                    source_key="OCX-9", source_id="9", title="Nine", work_state="intake")
    db.add_all([BuiltInToolConfig(tool_name="jira", project_id=project.id, config=connection, is_active=True),
                config, workflow, item])
    await db.commit()
    state = SimpleNamespace(db=db, admin=admin, project=project.id, config=config.id, workflow=workflow.id,
                            item=item.id, board=board.id, held=[], requests=[], during=None,
                            answer=lambda _request: httpx.Response(200, json=OFFERS))

    async def handle(request):
        state.held.append(db.in_transaction())
        state.requests.append((request.method, request.url.path))
        if state.during is not None:
            assert not state.held[-1], "the read holds a transaction"  # another writer would only time out on it
            during, state.during = state.during, None
            async with other_session() as other:
                connection = await other.connection()
                if connection.dialect.name == "sqlite":
                    await connection.exec_driver_sql("PRAGMA busy_timeout=1000")
                try:
                    await during(other)
                finally:
                    if connection.dialect.name == "sqlite":
                        await connection.exec_driver_sql("PRAGMA busy_timeout=120000")
                await other.commit()
        return state.answer(request)

    monkeypatch.setattr(db_core, "async_session_factory", other_session)  # a failed run frees its lease there
    for module in (jira_state_sync, jira_connector):
        monkeypatch.setattr(module, "egress_transport", lambda *_a, **_k: httpx.MockTransport(handle))
    return state


async def _preview(world):
    return await workflow_mapping.dry_run_work_item_transition(
        world.db, workflow_id=world.workflow, work_item_id=world.item, current_user=world.admin,
        payload={"to_state": "done"})


async def _sync(world, *, dry_run=False):
    return await jira_sync.run_jira_work_item_sync(
        world.db, config_id=world.config, current_user=world.admin, payload={}, dry_run=dry_run)


async def _stored(statement):
    async with other_session() as other:
        return (await other.execute(statement)).scalars().all()


def _found(*issues):
    return lambda _request: httpx.Response(200, json={"issues": list(issues), "total": len(issues)})


async def _items(world):
    return await _stored(select(WorkItem.source_key).where(WorkItem.sync_config_id == world.config))


async def test_the_preview_waits_without_a_transaction_and_a_rollback_leaves_nothing(world):
    result = await _preview(world)
    assert result["preview"]["jira_sync_preview"]["target_status"] == "Done"
    assert world.held == [False]
    await world.db.rollback()
    assert await _stored(select(WorkItemStateEvent).where(WorkItemStateEvent.work_item_id == world.item)) == []


@pytest.mark.parametrize(("model", "values"), [
    (WorkItem, {"sync_config_id": None}), (WorkItem, {"source_instance": "other"}),
    (WorkItemSyncConfig, {"is_active": False}),
], ids=["unbound", "mismatched", "deactivated"])
async def test_a_preview_without_an_active_binding_asks_nothing(world, model, values):
    row_id = world.item if model is WorkItem else world.board
    await world.db.execute(update(model).where(model.id == row_id).values(**values))
    await world.db.commit()
    sync = (await _preview(world))["preview"]["jira_sync_preview"]
    assert sync["will_mutate_jira"] is False and sync["effects"] == []
    assert world.requests == [], "a usable connection alone activates nothing"


@pytest.mark.parametrize("written", ["pending", "flushed", "core"])
async def test_a_read_never_commits_what_its_caller_has_changed(world, written):
    if written == "core":
        await world.db.execute(update(Project).where(Project.id == world.project).values(description="draft"))
    else:
        (await world.db.get(Project, world.project)).description = "draft"
        if written == "flushed":
            await world.db.flush()
    await _preview(world)
    assert world.held == [True], "the caller's transaction stays its own"
    await world.db.rollback()
    assert await _stored(select(Project.description).where(Project.id == world.project)) == [None]


async def test_a_read_inside_an_explicit_transaction_leaves_it_open(world):
    await world.db.rollback()
    world.admin = SimpleNamespace(id=(await _stored(select(User.id).where(User.username == "admin")))[0])
    async with world.db.begin():
        await _preview(world)
    assert world.held == [True]


async def _moved(other, world):
    await other.execute(update(WorkItem).where(WorkItem.id == world.item).values(work_state="review"))


async def _deactivated(other, world):
    await other.execute(update(WorkItemWorkflowDefinition).where(
        WorkItemWorkflowDefinition.id == world.workflow).values(is_active=False))


async def _user_disabled(other, world):
    await other.execute(update(User).where(User.id == world.admin.id).values(is_active=False))


@pytest.mark.parametrize(("change", "status", "code"), [
    (_moved, 409, "preview_stale"), (_deactivated, 409, "preview_stale"), (_user_disabled, 404, None),
])
async def test_what_changed_during_the_read_refuses_the_preview(world, change, status, code):
    world.during = lambda other: change(other, world)
    with pytest.raises(HTTPException) as refused:
        await _preview(world)
    assert refused.value.status_code == status
    assert code is None or refused.value.detail["code"] == code
    await world.db.rollback()
    assert await _stored(select(WorkItemStateEvent).where(WorkItemStateEvent.work_item_id == world.item)) == []


def _to_login(request):
    return _login() if request.url.path == "/login" else httpx.Response(302, headers={"Location": "/login"})


@pytest.mark.parametrize("answer", [
    lambda _r: _login(), _to_login, lambda _r: httpx.Response(302, headers={"Location": "/loop"}),
    lambda _r: httpx.Response(200, json={"message": "log in"}),
], ids=["login", "redirect-login", "redirect-loop", "other-json"])
async def test_a_login_or_redirect_answer_fails_before_any_write(world, answer):
    world.answer = answer
    with pytest.raises(HTTPException) as refused:
        await _preview(world)
    assert (refused.value.status_code, refused.value.detail["code"]) == (409, "tracker_answer_unusable")
    await world.db.rollback()
    async with other_session() as other:
        other.add(WorkItem(project_id=world.project, sync_config_id=world.config, source_type="jira",
                           source_instance="default", source_key="OCX-1", source_id="1", title="One",
                           work_state="intake"))
        await other.commit()
    with pytest.raises(HTTPException) as failed:
        await _sync(world)
    assert failed.value.detail["code"] == "tracker_answer_unusable"
    [run] = await _stored(select(WorkItemSyncRun).where(WorkItemSyncRun.sync_config_id == world.config))
    assert (run.status, run.error) == ("failed", "tracker_answer_unusable")
    assert await _stored(select(WorkItem.work_state).where(WorkItem.source_key == "OCX-1")) == ["intake"]
    assert {method for method, _path in world.requests} == {"GET"}


@pytest.mark.parametrize("dry_run", [True, False])
async def test_the_sync_reads_without_a_transaction(world, dry_run):
    world.answer = _found(_issue("OCX-1", summary="One"))
    result = await _sync(world, dry_run=dry_run)
    assert result["sync_run"]["status"] == "completed" and world.held and not any(world.held)
    await world.db.commit()
    assert await _items(world) == ([] if dry_run else ["OCX-1"])


async def test_a_sync_never_commits_what_its_caller_has_changed(world):
    (await world.db.get(Project, world.project)).description = "draft"
    world.answer = _found(_issue("OCX-1", summary="One"))
    await _sync(world)
    await world.db.rollback()
    assert await _stored(select(Project.description).where(Project.id == world.project)) == [None]
    assert await _items(world) == []


async def _narrowed(other, world):
    row = (await other.execute(select(BuiltInToolConfig).where(
        BuiltInToolConfig.project_id == world.project))).scalar_one()
    row.config = {**row.config, "jira_allowed_projects": ["OCX"]}


async def _disabled(other, world):
    await other.execute(update(WorkItemSyncConfig).where(WorkItemSyncConfig.id == world.config).values(
        is_active=False))


async def _refiltered(other, world):
    (await other.get(WorkItemSyncConfig, world.config)).filters_json = {"project_keys": ["ELSE"]}


@pytest.mark.parametrize("change", [_narrowed, _disabled, _refiltered])
async def test_an_intake_changed_during_the_read_imports_nothing(world, change):
    world.during = lambda other: change(other, world)
    world.answer = _found(_issue("OCX-1", summary="One"))
    with pytest.raises(HTTPException) as refused:
        await _sync(world)
    assert (refused.value.status_code, refused.value.detail["code"]) == (409, "intake_changed")
    assert await _items(world) == []
    lease = await _stored(select(WorkItemSyncConfig.run_lease_until).where(WorkItemSyncConfig.id == world.config))
    assert lease == [None], "the next run may start"


async def test_the_run_starts_before_its_read(world):
    seen = []

    async def note(other):
        seen.append(await other.scalar(select(func.count()).select_from(WorkItemSyncRun).where(
            WorkItemSyncRun.sync_config_id == world.config)))
        from app.time_utils import utc_now
        seen.append(utc_now())

    world.during, world.answer = note, _found()
    await _sync(world, dry_run=True)
    await world.db.commit()
    [run] = await _stored(select(WorkItemSyncRun).where(WorkItemSyncRun.sync_config_id == world.config))
    count, during = seen
    assert count == 0 and run.started_at <= during and run.created_at <= during


async def test_the_servicenow_intake_reads_without_a_transaction(world, monkeypatch):
    held = []

    async def connection(_db, _row):
        return {"servicenow_url": "https://sn.example.com"}

    async def listing(*_args):
        held.append(world.db.in_transaction())
        return servicenow_records.Listing(records={}, complete=True, base_url="", instance="sn.example.com")

    async def changed(*_args):
        held.append(world.db.in_transaction())
        return servicenow_records.Listed(entries=[], complete=True, instance="").changed

    monkeypatch.setattr(servicenow_records, "intake_connection", connection)
    monkeypatch.setattr(servicenow_records, "list_open_records", listing)
    monkeypatch.setattr(servicenow_records, "changed_closed_records", changed)
    row = WorkItemSyncConfig(name="SN", project_id=world.project, source_type="servicenow", connection_id="default",
                             created_by=world.admin.id, is_active=True)
    world.db.add(row)
    await world.db.commit()
    await world.db.refresh(row)
    result = await servicenow_intake.run_intake(world.db, row=row, user=world.admin, dry_run=False)
    assert held == [False, False] and result["sync_run"]["status"] == "completed"
