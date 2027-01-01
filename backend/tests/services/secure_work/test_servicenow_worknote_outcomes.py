"""A work note is only sent again when ServiceNow certainly did not write the first one."""

from __future__ import annotations

import httpx
import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.models import WorkExternalAction
from app.services.connector_auth.servicenow_password_grant import clear_password_token_cache
from app.services.secure_work.action_reconciliation import reconcile_action
from app.services.secure_work.servicenow.worknote import send_worknote
from tests.servicenow_intake_support import WritingStub, stub
from tests.services.secure_work.test_servicenow_intake_api import _analysed_item


@pytest.fixture
def sn(monkeypatch):
    yield from stub(monkeypatch, WritingStub())


async def _send(db, item, admin):
    return await send_worknote(db, item=item, user=admin, note_at=None, confirm=True)


async def _refused(db, item, admin):
    with pytest.raises(HTTPException) as refused:
        await _send(db, item, admin)
    return refused.value


async def _states(db):
    query = select(WorkExternalAction).execution_options(populate_existing=True)
    return sorted((action.state, action.active_item_id) for action in await db.scalars(query))


@pytest.mark.parametrize("status", [302, 408, 500, 501, 502, 503, 504, 507, 520])
async def test_an_unclear_answer_is_not_sent_again_before_a_check(db, sn, status):
    item, admin = await _analysed_item(db, servicenow_worknote_mode="table_api")
    sn.write_status = status
    first = await _refused(db, item, admin)
    assert (first.status_code, first.detail["code"]) == (409, "external_action_uncertain")
    assert await _states(db) == [("uncertain", item.id)]

    sn.write_status = 200
    assert (await _refused(db, item, admin)).detail["code"] == "servicenow_worknote_already_posted"
    with pytest.raises(HTTPException) as unverified:
        await reconcile_action(db, user=admin, item_id=item.id, action_id=first.detail["action_id"],
                               payload={"outcome": "not_applied"})
    assert unverified.value.detail["code"] == "external_action_verification_required"
    assert len(sn.writes) == 1


async def test_a_note_found_at_the_source_is_never_sent_again(db, sn):
    item, admin = await _analysed_item(db, servicenow_worknote_mode="table_api")
    sn.write_status = 500
    first = await _refused(db, item, admin)
    await reconcile_action(db, user=admin, item_id=item.id, action_id=first.detail["action_id"],
                           payload={"outcome": "applied", "verified_at_source": True})
    await db.commit()
    sn.write_status = 200
    assert (await _refused(db, item, admin)).detail["code"] == "servicenow_worknote_already_posted"
    assert await _states(db) == [("completed", None)] and len(sn.writes) == 1


@pytest.mark.parametrize("status", [400, 403, 404, 422, 429])
async def test_a_clear_rejection_can_be_sent_again(db, sn, status):
    item, admin = await _analysed_item(db, servicenow_worknote_mode="table_api")
    sn.write_status = status
    first = await _refused(db, item, admin)
    assert (first.status_code, first.detail["code"]) == (502, "servicenow_worknote_failed")
    assert await _states(db) == [("not_sent", None)]
    sn.write_status = 200
    assert (await _send(db, item, admin))["state"] == "posted"


@pytest.mark.parametrize("error", [httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout])
async def test_a_failure_before_the_send_can_be_sent_again(db, sn, error):
    item, admin = await _analysed_item(db, servicenow_worknote_mode="table_api")
    handle = sn.handle

    async def unreachable(request):
        if request.method == "PATCH":
            raise error("not sent", request=request)
        return await handle(request)

    sn.handle = unreachable
    assert (await _refused(db, item, admin)).detail["code"] == "servicenow_worknote_failed"
    assert await _states(db) == [("not_sent", None)] and sn.writes == []
    sn.handle = handle
    assert (await _send(db, item, admin))["state"] == "posted"


async def test_a_refused_token_request_can_be_sent_again(db, sn):
    item, admin = await _analysed_item(db, servicenow_worknote_mode="table_api")
    clear_password_token_cache()
    sn.token_answer = (500, {})
    assert (await _refused(db, item, admin)).detail["code"] == "servicenow_worknote_failed"
    assert await _states(db) == [("not_sent", None)] and sn.writes == []
    sn.token_answer = None
    assert (await _send(db, item, admin))["state"] == "posted"
