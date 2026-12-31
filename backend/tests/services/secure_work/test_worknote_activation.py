"""A work note needs the record's active Work intake; a ServiceNow connection alone never enables it."""

from __future__ import annotations

import pytest
from fastapi import HTTPException
from sqlalchemy import select, update

from app.models import WorkExternalAction, WorkItem, WorkItemSyncConfig
from app.services.secure_work.servicenow import worknote
from app.services.secure_work.servicenow.worknote import send_worknote
from tests.servicenow_intake_support import WritingStub, stub
from tests.services.secure_work.test_servicenow_intake_api import _analysed_item


@pytest.fixture
def sn(monkeypatch):
    yield from stub(monkeypatch, WritingStub())


async def _change(db, model, row_id, **values):
    await db.execute(update(model).where(model.id == row_id).values(**values)
                     .execution_options(synchronize_session=False))
    await db.commit()


async def _refused(db, item, admin, *, confirm):
    with pytest.raises(HTTPException) as refused:
        await send_worknote(db, item=item, user=admin, note_at=None, confirm=confirm)
    return refused.value.detail["code"]


@pytest.mark.parametrize("confirm", [False, True])
@pytest.mark.parametrize(("values", "code"), [
    ({"is_active": False}, "work_intake_inactive"),
    ({"sync_options_json": {"sync_mode": "dry_run_only"}}, "work_write_back_disabled"),
])
async def test_a_changed_intake_refuses_the_note_despite_a_stale_session(db, sn, confirm, values, code):
    item, admin = await _analysed_item(db, servicenow_worknote_mode="table_api")
    held = await db.get(WorkItemSyncConfig, item.sync_config_id)
    await _change(db, WorkItemSyncConfig, held.id, **values)
    assert held.is_active is True
    assert await _refused(db, item, admin, confirm=confirm) == code
    assert sn.writes == []


async def test_a_connection_without_a_work_binding_sends_nothing(db, sn):
    item, admin = await _analysed_item(db, servicenow_worknote_mode="table_api")
    await _change(db, WorkItem, item.id, sync_config_id=None)
    assert await _refused(db, item, admin, confirm=True) == "work_binding_missing"
    assert sn.writes == []


async def test_a_deactivation_while_the_note_waits_for_its_claim_sends_nothing(db, sn, monkeypatch):
    item, admin = await _analysed_item(db, servicenow_worknote_mode="table_api")
    config_id, claim = item.sync_config_id, worknote._claim

    async def late(*args):
        await _change(db, WorkItemSyncConfig, config_id, is_active=False)
        return await claim(*args)

    monkeypatch.setattr(worknote, "_claim", late)
    assert await _refused(db, item, admin, confirm=True) == "work_intake_inactive"
    assert sn.writes == [] and (await db.scalars(select(WorkExternalAction))).all() == []
    await db.refresh(item)
    assert "worknote_posted_at" not in item.source_fields_json["platform_notes"][0]


async def test_an_active_intake_still_sends_the_note(db, sn):
    item, admin = await _analysed_item(db, servicenow_worknote_mode="table_api")
    sent = await send_worknote(db, item=item, user=admin, note_at=None, confirm=True)
    assert sent["state"] == "posted" and len(sn.writes) == 1
