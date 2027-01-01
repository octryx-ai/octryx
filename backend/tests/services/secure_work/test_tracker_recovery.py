"""Writing to a tracker and changing local state have independent failure points."""

import httpx
import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.models import KillSwitchLog, User, WorkExternalAction, WorkItem, WorkItemWorkflowDefinition
from app.services.operations import emergency_stop
from app.services.secure_work import workflow_mapping
from app.services.secure_work.jira.intake_source import SOURCE
from tests.services.auth.test_emergency_stop import _world
from tests.work_binding_support import bind_to_intake


async def _job(db, monkeypatch, driver):
    admin = await db.scalar(select(User).where(User.username == "admin"))
    workflow = WorkItemWorkflowDefinition(
        name="Review", states_json=[], is_active=True, created_by=admin.id,
        mappings_json={"done": {"comment_template": "Ready.", "sync_back": True}},
        sync_policy_json={"sync_mode": "execute"},
    )
    item = WorkItem(source_type="jira", source_instance="test", source_key="T-1", title="Review", work_state="intake")
    db.add(workflow)
    await bind_to_intake(db, item)
    await db.commit()
    monkeypatch.setattr(SOURCE, "state_sync_driver", driver)

    async def preview(*args, **kwargs):
        return None

    monkeypatch.setattr(SOURCE, "check_transition", preview)
    ids = item.id, workflow.id, admin.id

    async def apply():
        return await workflow_mapping.transition_work_item(
            db, workflow_id=ids[1], work_item_id=ids[0], current_user=await db.get(User, ids[2]),
            payload={"to_state": "done"}, bind_preview=False, by_person=True,
        )

    return apply


async def test_response_lost_after_comment_requires_reconciliation(db, monkeypatch):
    sent = []

    async def driver(db, **kwargs):
        sent.append("accepted")
        raise httpx.ReadTimeout("lost response")

    apply = await _job(db, monkeypatch, driver)
    with pytest.raises(HTTPException) as lost:
        await apply()
    await db.rollback()
    assert lost.value.detail["code"] == "external_action_uncertain"
    with pytest.raises(HTTPException) as retry:
        await apply()
    assert retry.value.detail["action_id"] == lost.value.detail["action_id"]
    from app.services.secure_work.action_reconciliation import list_actions, reconcile_action

    admin = await db.scalar(select(User).where(User.username == "admin"))
    item = await db.scalar(select(WorkItem).where(WorkItem.source_key == "T-1"))
    history = await list_actions(db, user=admin, item_id=item.id)
    assert history["items"][0]["state"] == "uncertain"
    args = dict(user=admin, item_id=item.id, action_id=lost.value.detail["action_id"])
    with pytest.raises(HTTPException) as unverified:
        await reconcile_action(db, **args, payload={"outcome": "applied"})
    assert unverified.value.status_code == 422
    payload = {"outcome": "applied", "verified_at_source": True}
    await reconcile_action(db, **args, payload=payload)
    await db.commit()
    assert item.work_state == "done"
    with pytest.raises(HTTPException) as closed:
        await reconcile_action(db, **args, payload=payload)
    assert closed.value.status_code == 409
    with pytest.raises(HTTPException) as repeat:
        await apply()
    assert repeat.value.detail["code"] == "external_action_completed"
    assert sent == ["accepted"]


async def test_remote_receipt_survives_rollback_of_the_local_transition(db, monkeypatch):
    sent = []

    async def driver(db, **kwargs):
        sent.append(1)
        return {"executed": True, "comment_posted": True}

    apply = await _job(db, monkeypatch, driver)
    await apply()
    await db.rollback()
    await apply()
    await db.commit()
    assert sent == [1]
    [action] = (await db.scalars(select(WorkExternalAction))).all()
    assert action.state == "completed" and action.active_item_id is None
    with pytest.raises(HTTPException) as repeat:
        await apply()
    assert repeat.value.detail["action_id"] == action.id
    assert sent == [1]


async def test_already_stopped_workspace_cannot_dispatch(client, db, monkeypatch):
    async def driver(db, **kwargs):
        pytest.fail("dispatched despite stop")

    apply = await _job(db, monkeypatch, driver)
    admin = await db.scalar(select(User).where(User.username == "admin"))
    await emergency_stop.stop(db, admin, None, "stop")
    await db.commit()
    with pytest.raises(HTTPException) as err:
        await apply()
    assert err.value.detail["code"] == "emergency_stop"


async def test_partial_stop_keeps_the_hold_and_device_audit(client, db, monkeypatch):
    world = await _world(db)
    workspace, job_id = world["alpha"].id, world["job"].id

    async def crash(*args, **kwargs):
        raise RuntimeError("paused failed")

    monkeypatch.setattr(emergency_stop, "pause_run", crash)
    with pytest.raises(RuntimeError, match="paused failed"):
        await emergency_stop.stop(db, world["lead"], workspace, "stop")
    await db.rollback()
    assert await emergency_stop.new_starts_held(db, workspace)
    checkpoint = await db.scalar(select(KillSwitchLog).where(KillSwitchLog.project_id == workspace))
    assert job_id in checkpoint.details["stopped_device_jobs"]
    assert checkpoint.details["stage"] == "devices_stopped"


async def test_incomplete_receipt_can_be_inspected_without_releasing_the_active_slot(db, monkeypatch):
    from app.services.secure_work.action_reconciliation import list_actions, reconcile_action

    await _job(db, monkeypatch, None)
    admin = await db.scalar(select(User).where(User.username == "admin"))
    item = await db.scalar(select(WorkItem).where(WorkItem.source_key == "T-1"))
    action = WorkExternalAction(
        id="pending", work_item_id=item.id, active_item_id=item.id, actor_id=admin.id,
        target="tracker", state="uncertain", fingerprint="pending", receipt={},
    )
    db.add(action)
    await db.flush()
    history = await list_actions(db, user=admin, item_id=item.id)
    [summary] = history["items"]
    assert summary["from_state"] is None and summary["to_state"] is None and summary["steps"] == {}
    for outcome in ("applied", "not_applied"):
        with pytest.raises(HTTPException) as invalid:
            await reconcile_action(db, user=admin, item_id=item.id, action_id=action.id,
                                   payload={"outcome": outcome, "verified_at_source": True})
        assert invalid.value.status_code == 409
        assert invalid.value.detail["code"] == "external_action_receipt_incomplete"
    assert action.active_item_id == item.id and action.state == "uncertain" and item.work_state == "intake"
