"""Connector writes hold no transaction while they wait and never repeat a write whose outcome is unknown."""

from __future__ import annotations

import asyncio

import httpx
import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.models import WorkExternalAction
from app.services.secure_work.jira import jira_default_states
from app.services.secure_work.jira.jira_default_states import move_by_status_category
from app.services.secure_work.servicenow import worknote
from app.services.secure_work.servicenow.worknote import send_worknote
from tests.phased_workflow_fixtures import admin_user
from tests.servicenow_intake_support import WritingStub, stub
from tests.services.secure_work.test_servicenow_intake_api import _analysed_item
from tests.test_run_moves_jira_item import WITH_REVIEW, _jira_item


@pytest.fixture
def sn(monkeypatch):
    yield from stub(monkeypatch, WritingStub())


async def _actions(db):
    return list(await db.scalars(select(WorkExternalAction).execution_options(populate_existing=True)))


def _jira(monkeypatch, answer, *, lookup=None):
    # Jira offers a review transition; ``answer`` handles the write. Returns the methods that reached it.
    calls = []

    async def handler(request):
        calls.append(request.method)
        if request.method == "GET":
            return lookup(request) if lookup else httpx.Response(200, json={"transitions": WITH_REVIEW})
        return answer(request)

    async def access(_item, _db):
        return "https://jira.test", {"Authorization": "Basic x"}, True, None, None

    monkeypatch.setattr(jira_default_states, "_jira_access", access)
    monkeypatch.setattr(jira_default_states, "egress_transport", lambda _name: httpx.MockTransport(handler))
    return calls


async def _move(db, item, admin):
    return await move_by_status_category(db, item, current_user=admin, to_state="review", reason="PR open")


def _raise(error):
    def answer(request):
        raise error("no answer", request=request)

    return answer


async def test_the_default_jira_move_holds_no_transaction_while_jira_answers(db, monkeypatch):
    held = []

    def answer(_request):
        held.append(db.in_transaction())
        return httpx.Response(204)

    def lookup(_request):
        held.append(db.in_transaction())
        return httpx.Response(200, json={"transitions": WITH_REVIEW})

    _jira(monkeypatch, answer, lookup=lookup)
    item, admin = await _jira_item(db), await admin_user(db)
    assert (await _move(db, item, admin))["status"] == "applied"
    assert held == [False, False]


async def test_an_accepted_default_move_is_not_sent_again_after_a_local_rollback(db, monkeypatch):
    calls = _jira(monkeypatch, lambda _request: httpx.Response(204))
    item, admin = await _jira_item(db), await admin_user(db)
    await db.commit()
    await _move(db, item, admin)
    await db.rollback()
    await db.refresh(item)
    await db.refresh(admin)
    assert item.work_state == "intake"
    again = await _move(db, item, admin)
    assert (again["status"], again["jira"]["status"], item.source_status) == ("applied", "executed", "In Review")
    assert calls.count("POST") == 1


@pytest.mark.parametrize("answer", [_raise(httpx.ReadTimeout), lambda _request: httpx.Response(504)])
async def test_an_unknown_default_move_waits_for_a_check_instead_of_a_repeat(db, monkeypatch, answer):
    calls = _jira(monkeypatch, answer)
    item, admin = await _jira_item(db), await admin_user(db)
    for _ in range(2):
        result = await _move(db, item, admin)
        assert (result["status"], result["reason"]) == ("skipped", "external_action_uncertain")
    assert item.work_state == "intake" and calls.count("POST") == 1
    [action] = await _actions(db)
    assert (action.state, action.active_item_id) == ("uncertain", item.id)


@pytest.mark.parametrize(("answer", "lookup"), [
    (lambda _request: httpx.Response(403), None),
    (_raise(httpx.ConnectError), None),
    (None, _raise(httpx.ReadTimeout)),
    (None, lambda _request: httpx.Response(200, text="not json")),
])
async def test_a_definite_jira_failure_still_moves_the_board_and_frees_the_item(db, monkeypatch, answer, lookup):
    _jira(monkeypatch, answer, lookup=lookup)
    item, admin = await _jira_item(db), await admin_user(db)
    result = await _move(db, item, admin)
    assert (result["status"], result["jira"]["status"], item.work_state) == ("applied", "failed", "review")
    [action] = await _actions(db)
    assert (action.state, action.active_item_id) == ("not_sent", None)


async def test_a_gateway_timeout_keeps_the_worknote_claim(db, sn):
    item, admin = await _analysed_item(db, servicenow_worknote_mode="table_api")
    sn.write_status = 504
    for code in ("external_action_uncertain", "servicenow_worknote_already_posted"):
        with pytest.raises(HTTPException) as refused:
            await send_worknote(db, item=item, user=admin, note_at=None, confirm=True)
        assert refused.value.detail["code"] == code
    assert len(sn.writes) == 1
    [action] = await _actions(db)
    assert action.state == "uncertain"


@pytest.mark.parametrize("error", [asyncio.CancelledError, RuntimeError])
async def test_an_interrupted_worknote_is_recorded_as_uncertain(db, sn, monkeypatch, error):
    item, admin = await _analysed_item(db, servicenow_worknote_mode="table_api")

    async def interrupted(*_args):
        assert not db.in_transaction()
        raise error

    monkeypatch.setattr(worknote, "_post", interrupted)
    with pytest.raises(error):
        await send_worknote(db, item=item, user=admin, note_at=None, confirm=True)
    await db.rollback()
    [action] = await _actions(db)
    assert (action.state, action.receipt["steps"]) == ("uncertain", {"worknote": "sending"})


async def test_an_accepted_worknote_survives_a_rollback_of_the_request(db, sn):
    item, admin = await _analysed_item(db, servicenow_worknote_mode="table_api")
    await send_worknote(db, item=item, user=admin, note_at=None, confirm=True)
    await db.rollback()
    [action] = await _actions(db)
    assert (action.state, action.receipt["steps"]) == ("completed", {"worknote": "accepted"})
