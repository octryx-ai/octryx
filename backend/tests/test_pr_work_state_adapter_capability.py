"""The host dispatches a pull request's move to whichever adapter offers it, and only through an executing intake."""

from __future__ import annotations

import sys
import uuid
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.models import WorkExternalAction, WorkItemStateEvent, WorkItemSyncConfig
from app.models.runtime.secure_work import WorkItem
from app.services.secure_work.external_actions import run_tracker_action
from app.services.secure_work.intake.registry import (
    GENERIC_SYNC_TASK_TYPE,
    SourceEntry,
    SourceRegistry,
    source_for,
    use_registry,
)
from app.services.workflow_runs.platform import pr_work_state
from tests.agent_definition_revision_fixtures import make_project
from tests.phased_workflow_fixtures import admin_user

pytestmark = pytest.mark.asyncio

MODULE = "acme_move_adapter"
MODE = "default_status_category"
EXECUTE = {"sync_mode": "execute"}
REFUSED = [
    ({"active": False}, "work_intake_inactive"),
    ({"bound": False}, "work_binding_missing"),
    ({"instance": "other"}, "work_binding_mismatch"),
    ({"options": {"sync_mode": "dry_run_only"}}, "work_write_back_disabled"),
    ({"options": {}}, "work_write_back_disabled"),
]


class ReadOnlySource:
    source_type = "acme"
    label = "Acme"
    connector = None
    key_field = None
    what_keys = ()
    analyzes_after_sync = False

    def _unused(self, *args, **kwargs):
        raise AssertionError("a move calls no intake operation")

    scope_key = wants_auto_analysis = draft_what = save = discover = count = _unused
    require_connection = preview = sync = reschedule = run_scheduled = _unused


class MovingSource(ReadOnlySource):
    # Checks no activation itself: the host must.
    def __init__(self, refusal=None):
        self.moves, self.refusal = [], refusal

    async def move_by_status_category(self, db, item, *, current_user, to_state, reason):
        self.moves.append((item.source_key, to_state, reason, current_user.username))
        if self.refusal is not None:
            raise self.refusal
        item.work_state = to_state
        return {"status": "applied", "to_state": to_state, "mode": "acme"}


@pytest.fixture
def install(monkeypatch):
    def _install(source):
        module = ModuleType(MODULE)
        module.SOURCE = source
        monkeypatch.setitem(sys.modules, MODULE, module)
        return use_registry(SourceRegistry([SourceEntry("acme", "Acme", GENERIC_SYNC_TASK_TYPE, f"{MODULE}:SOURCE")]))

    return _install


async def _item(db, *, options=None, active=True, bound=True, instance="t", work_state="intake"):
    admin, project = await admin_user(db), await make_project(db)
    intake = WorkItemSyncConfig(name="Intake", project_id=project.id, source_type="acme", source_instance=instance,
                                is_active=active, sync_options_json=EXECUTE if options is None else options,
                                created_by=admin.id)
    db.add(intake)
    await db.flush()
    item = WorkItem(source_type="acme", source_instance="t", source_key=f"AC-{uuid.uuid4().hex[:8]}", title="Story",
                    work_state=work_state, project_id=project.id, issue_type="story",
                    sync_config_id=intake.id if bound else None)
    db.add(item)
    await db.commit()
    return item, admin


async def _move(db, monkeypatch, item, admin):
    events = []
    monkeypatch.setattr(pr_work_state, "record_event", lambda _db, _run, _kind, detail: events.append(detail))
    run = SimpleNamespace(title="r", requested_by=admin.id, project_id=item.project_id)
    result = await pr_work_state.move_item(db, run, item, admin, "review", "PR open")
    [event] = events
    return result, event


async def _action(db, item, admin, state):
    db.add(WorkExternalAction(
        id=str(uuid.uuid4()), work_item_id=item.id, active_item_id=item.id, actor_id=admin.id, fingerprint="f",
        target="acme", state=state, receipt={"from_state": "intake", "to_state": "review", "workflow_id": MODE}))
    await db.commit()


async def test_the_host_names_no_provider_module():
    text = Path(pr_work_state.__file__).read_text(encoding="utf-8")
    assert "secure_work.jira" not in text and '== "jira"' not in text


async def test_the_shipped_adapter_offers_the_move():
    from app.services.secure_work.jira.jira_default_states import move_by_status_category

    assert source_for("jira").move_by_status_category is move_by_status_category


async def test_an_executing_intake_reaches_a_third_providers_move(db, monkeypatch, install):
    source = MovingSource()
    with install(source):
        item, admin = await _item(db)
        result, event = await _move(db, monkeypatch, item, admin)
    assert source.moves == [(item.source_key, "review", "PR open", admin.username)]
    assert (result["status"], event["result"], item.work_state) == ("applied", "applied", "review")


@pytest.mark.parametrize(("setup", "code"), REFUSED)
async def test_the_host_refuses_the_adapter_and_moves_only_the_board(db, monkeypatch, install, setup, code):
    source = MovingSource()
    with install(source):
        item, admin = await _item(db, **setup)
        result, event = await _move(db, monkeypatch, item, admin)
    assert (source.moves, item.work_state) == ([], "review")
    assert (result["status"], event["mode"], event["jira"]) == ("applied", MODE, {"status": code})
    [stored] = await db.scalars(select(WorkItemStateEvent).where(WorkItemStateEvent.work_item_id == item.id))
    assert (stored.from_state, stored.to_state, stored.source) == ("intake", "review", "platform_lifecycle")
    assert stored.jira_sync_preview_json == {"mode": MODE, "will_mutate_jira": False, "execution": {"status": code}}


async def test_an_unsettled_write_keeps_the_item_when_the_intake_is_off(db, monkeypatch, install):
    source = MovingSource()
    with install(source):
        item, admin = await _item(db, active=False)
        await _action(db, item, admin, "uncertain")
        result, _event = await _move(db, monkeypatch, item, admin)
    assert (result["status"], result["reason"]) == ("skipped", "external_action_uncertain")
    assert (source.moves, item.work_state) == ([], "intake")


async def test_a_confirmed_write_is_finished_locally_after_the_intake_was_switched_off(db, monkeypatch, install):
    async def confirmed(_own, **_):
        return {"executed": True, "transition_name": "Go", "resulting_status": "In Review"}

    source = MovingSource()
    with install(source):
        item, admin = await _item(db)
        await run_tracker_action(db, driver=confirmed, item=item, workflow=SimpleNamespace(id=MODE), preview={
            "from_state": "intake", "to_state": "review", "applied_by": {"user_id": admin.id},
            "jira_sync_preview": {"effects_hash": MODE}})
        await db.rollback()
        for row in (item, admin):
            await db.refresh(row)
        (await db.get(WorkItemSyncConfig, item.sync_config_id)).is_active = False
        await db.commit()
        _result, event = await _move(db, monkeypatch, item, admin)
    assert (source.moves, item.work_state, item.source_status) == ([], "review", "In Review")
    assert event["jira"] == {"status": "executed", "transition_name": "Go", "resulting_status": "In Review"}


@pytest.mark.parametrize("active", [True, False])
async def test_a_finished_item_stays(db, monkeypatch, install, active):
    source = MovingSource()
    with install(source):
        item, admin = await _item(db, active=active, work_state="done")
        result, _event = await _move(db, monkeypatch, item, admin)
    assert (result["reason"], item.work_state, source.moves) == ("terminal_state", "done", [])


async def test_a_refusal_of_the_adapter_does_not_break_the_run(db, monkeypatch, install):
    with install(MovingSource(HTTPException(409, detail={"code": "acme_locked"}))):
        item, admin = await _item(db)
        result, event = await _move(db, monkeypatch, item, admin)
    assert (result["status"], event["reason"], item.work_state) == ("skipped", "acme_locked", "intake")


async def test_an_adapter_without_the_capability_keeps_the_former_answer(db, monkeypatch, install):
    with install(ReadOnlySource()):
        item, admin = await _item(db)
        result, _event = await _move(db, monkeypatch, item, admin)
    assert (result["status"], result["reason"], item.work_state) == ("skipped", "no_workflow_in_scope", "intake")


async def test_an_absent_adapter_is_named(db, monkeypatch):
    with use_registry(SourceRegistry()):
        item, admin = await _item(db)
        result, _event = await _move(db, monkeypatch, item, admin)
    assert (result["status"], result["reason"], item.work_state) == ("skipped", "work_adapter_missing", "intake")
