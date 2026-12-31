"""A move no workflow defines reaches Jira only through the item's active, executing intake; the board moves anyway."""

from __future__ import annotations

import httpx
import pytest
from sqlalchemy import select, update

from app.models import WorkExternalAction, WorkItemStateEvent, WorkItemSyncConfig
from app.services.secure_work.jira import jira_default_states
from app.services.secure_work.jira.jira_default_states import move_by_status_category
from tests.agent_definition_revision_fixtures import make_project
from tests.phased_workflow_fixtures import admin_user
from tests.test_run_moves_jira_item import WITH_REVIEW, _jira_item

INACTIVE = ({"is_active": False}, "work_intake_inactive")
DRY_RUN = ({"sync_options_json": {"sync_mode": "dry_run_only"}}, "work_write_back_disabled")
NO_MODE = ({"sync_options_json": {}}, "work_write_back_disabled")


async def _change(db, item, values):
    await db.execute(update(WorkItemSyncConfig).where(WorkItemSyncConfig.id == item.sync_config_id).values(**values)
                     .execution_options(synchronize_session=False))
    await db.commit()


def _jira(monkeypatch, *, on_access=None, on_lookup=None):
    # The hooks stand for another process that changes the intake while the move is under way.
    seen = []

    async def handler(request):
        seen.append(request.method)
        if request.method != "GET":
            return httpx.Response(204)
        if on_lookup:
            await on_lookup()
        return httpx.Response(200, json={"transitions": WITH_REVIEW})

    async def access(_item, own):
        seen.append("access")
        if on_access:
            await on_access(own)
        return "https://jira.test", {"Authorization": "Basic x"}, True, None, None

    monkeypatch.setattr(jira_default_states, "_jira_access", access)
    monkeypatch.setattr(jira_default_states, "egress_transport", lambda _name: httpx.MockTransport(handler))
    return seen


async def _move(db, item, admin):
    return await move_by_status_category(db, item, current_user=admin, to_state="review", reason="PR open")


async def _actions(db):
    return list(await db.scalars(select(WorkExternalAction).execution_options(populate_existing=True)))


async def _assert_local_only(db, item, result, code):
    assert (result["status"], result.get("jira"), item.work_state, item.source_status) == (
        "applied", {"status": code}, "review", "To Do")
    [event] = await db.scalars(select(WorkItemStateEvent).where(WorkItemStateEvent.work_item_id == item.id))
    assert event.jira_sync_preview_json["will_mutate_jira"] is False


@pytest.mark.parametrize(("values", "code"), [INACTIVE, DRY_RUN, NO_MODE])
async def test_a_switched_off_intake_gets_no_lookup(db, monkeypatch, values, code):
    seen = _jira(monkeypatch)
    item, admin = await _jira_item(db), await admin_user(db)
    await _change(db, item, values)
    await _assert_local_only(db, item, await _move(db, item, admin), code)
    assert (seen, await _actions(db)) == ([], [])


async def test_an_active_intake_elsewhere_in_the_workspace_does_not_serve_an_unbound_item(db, monkeypatch):
    seen = _jira(monkeypatch)
    project, admin = await make_project(db), await admin_user(db)
    await _jira_item(db, project_id=project.id)
    item = await _jira_item(db, project_id=project.id, bound=False)
    await _assert_local_only(db, item, await _move(db, item, admin), "work_binding_missing")
    assert seen == []


async def test_an_intake_of_another_instance_does_not_serve_the_item(db, monkeypatch):
    seen = _jira(monkeypatch)
    item, admin = await _jira_item(db), await admin_user(db)
    await _change(db, item, {"source_instance": "other-cloud"})
    await _assert_local_only(db, item, await _move(db, item, admin), "work_binding_mismatch")
    assert seen == []


@pytest.mark.parametrize(("values", "code"), [INACTIVE, DRY_RUN])
async def test_an_intake_switched_off_before_the_lookup_gets_no_request(db, monkeypatch, values, code):
    item, admin = await _jira_item(db), await admin_user(db)
    seen = _jira(monkeypatch, on_access=lambda own: _change(own, item, values))
    await _assert_local_only(db, item, await _move(db, item, admin), code)
    assert seen == ["access"]
    [action] = await _actions(db)
    assert (action.state, action.active_item_id) == ("not_sent", None)


@pytest.mark.parametrize(("values", "code"), [INACTIVE, DRY_RUN])
async def test_an_intake_switched_off_during_the_lookup_gets_no_write_and_the_board_moves(
    db, monkeypatch, values, code,
):
    item, admin = await _jira_item(db), await admin_user(db)
    seen = _jira(monkeypatch, on_lookup=lambda: _change(db, item, values))
    await _assert_local_only(db, item, await _move(db, item, admin), code)
    assert seen == ["access", "GET"]
    [action] = await _actions(db)
    assert (action.state, action.active_item_id, action.receipt.get("steps")) == ("not_sent", None, None)
