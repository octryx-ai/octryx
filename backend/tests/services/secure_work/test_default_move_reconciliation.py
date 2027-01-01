"""An operator can settle an uncertain move that ran without a workflow definition, and redirects never confirm a write."""

from __future__ import annotations

import httpx
import pytest
from sqlalchemy import select

from app.models import WorkExternalAction, WorkItemStateEvent, WorkItemWorkflowDefinition
from app.services.secure_work.action_reconciliation import reconcile_action
from app.services.secure_work.jira import jira_default_states
from app.services.secure_work.jira.jira_default_states import move_by_status_category
from tests.phased_workflow_fixtures import admin_user
from tests.test_run_moves_jira_item import WITH_REVIEW, _jira_item


def _jira(monkeypatch, answer, *, lookup=None):
    # Jira offers a review transition; ``answer`` handles the write. Returns every request as (method, path).
    calls = []

    def handler(request):
        calls.append((request.method, request.url.path))
        if request.url.path == "/login":
            return httpx.Response(200, text="Sign in")
        if request.method == "GET":
            return lookup(request) if lookup else httpx.Response(200, json={"transitions": WITH_REVIEW})
        return answer(request)

    async def access(_item, _db):
        return "https://jira.test", {"Authorization": "Basic x"}, True, None, None

    monkeypatch.setattr(jira_default_states, "_jira_access", access)
    monkeypatch.setattr(jira_default_states, "egress_transport", lambda _name: httpx.MockTransport(handler))
    return calls


def _writes(calls):
    return [path for method, path in calls if method == "POST"]


def _lost(request):
    raise httpx.ReadTimeout("no answer", request=request)


def _redirect(status, location):
    return lambda _request: httpx.Response(status, headers={"Location": location})


async def _move(db, item, admin):
    return await move_by_status_category(db, item, current_user=admin, to_state="review", reason="PR open")


async def _action(db):
    [action] = await db.scalars(select(WorkExternalAction).execution_options(populate_existing=True))
    return action


async def _events(db, item):
    return list(await db.scalars(select(WorkItemStateEvent).where(WorkItemStateEvent.work_item_id == item.id)))


async def _settle(db, admin, item, action, outcome="applied"):
    await reconcile_action(db, user=admin, item_id=item.id, action_id=action.id,
                           payload={"outcome": outcome, "verified_at_source": True})
    await db.commit()


async def _uncertain_action(db, item, admin, workflow_id):
    action = WorkExternalAction(
        id="uncertain-1", work_item_id=item.id, active_item_id=item.id, actor_id=admin.id, fingerprint="f",
        target="tracker", state="uncertain",
        receipt={"from_state": "intake", "to_state": "review", "workflow_id": workflow_id},
    )
    db.add(action)
    await db.commit()
    return action


async def test_a_lost_default_move_is_confirmed_by_an_operator_without_a_second_write(db, monkeypatch):
    calls = _jira(monkeypatch, _lost)
    item, admin = await _jira_item(db), await admin_user(db)
    assert (await _move(db, item, admin))["reason"] == "external_action_uncertain"
    await _settle(db, admin, item, await _action(db))
    action = await _action(db)
    assert (item.work_state, action.state, action.active_item_id) == ("review", "completed", None)
    [event] = await _events(db, item)
    assert (event.workflow_id, event.from_state, event.to_state, event.source) == (
        None, "intake", "review", "external_reconciliation")
    assert (await _move(db, item, admin))["status"] == "unchanged"
    assert len(_writes(calls)) == 1


async def test_a_default_move_checked_as_not_applied_can_be_sent_again(db, monkeypatch):
    calls = _jira(monkeypatch, _lost)
    item, admin = await _jira_item(db), await admin_user(db)
    await _move(db, item, admin)
    await _settle(db, admin, item, await _action(db), "not_applied")
    assert (item.work_state, await _events(db, item)) == ("intake", [])
    calls = _jira(monkeypatch, lambda _request: httpx.Response(204))
    assert (await _move(db, item, admin))["status"] == "applied"
    assert len(_writes(calls)) == 1


async def test_a_stored_marker_is_kept_as_evidence_and_never_as_a_workflow(db):
    item, admin = await _jira_item(db), await admin_user(db)
    await _settle(db, admin, item, await _uncertain_action(db, item, admin, "some_older_marker"))
    [event] = await _events(db, item)
    assert event.workflow_id is None
    assert event.jira_sync_preview_json["unresolved_workflow_ref"] == "some_older_marker"


async def test_a_real_workflow_stays_linked_to_the_reconciled_event(db):
    item, admin = await _jira_item(db), await admin_user(db)
    workflow = WorkItemWorkflowDefinition(name="Review", states_json=[], is_active=True, created_by=admin.id,
                                          mappings_json={}, sync_policy_json={})
    db.add(workflow)
    await db.flush()
    await _settle(db, admin, item, await _uncertain_action(db, item, admin, workflow.id))
    [event] = await _events(db, item)
    assert event.workflow_id == workflow.id
    assert "unresolved_workflow_ref" not in event.jira_sync_preview_json


@pytest.mark.parametrize("status", [301, 302, 303, 307, 308])
@pytest.mark.parametrize("location", ["/login", "/moved"])
async def test_a_redirected_write_is_uncertain_and_sent_once(db, monkeypatch, status, location):
    def answer(request):
        if request.url.path == "/moved":
            return httpx.Response(204)
        return _redirect(status, location)(request)

    calls = _jira(monkeypatch, answer)
    item, admin = await _jira_item(db), await admin_user(db)
    for _ in range(2):
        result = await _move(db, item, admin)
        assert (result["status"], result.get("reason")) == ("skipped", "external_action_uncertain")
    assert [method for method, _path in calls] == ["GET", "POST"]
    action = await _action(db)
    assert (item.work_state, action.state, action.receipt["steps"]) == (
        "intake", "uncertain", {"transition": "unconfirmed"})


async def test_a_redirected_lookup_sends_no_write(db, monkeypatch):
    calls = _jira(monkeypatch, None, lookup=_redirect(302, "/login"))
    item, admin = await _jira_item(db), await admin_user(db)
    result = await _move(db, item, admin)
    assert result["jira"] == {"status": "failed", "detail": "transitions lookup 302"}
    assert [method for method, _path in calls] == ["GET"]
    assert (await _action(db)).state == "not_sent"
