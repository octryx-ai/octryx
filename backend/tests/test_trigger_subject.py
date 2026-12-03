from __future__ import annotations

from datetime import timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy import func, select

from app.models import (
    AuditLog,
    Notification,
    Task,
    TaskRun,
    TriggerDelivery,
    WorkflowRun,
    WorkflowRunEvent,
    WorkItem,
    WorkItemSyncConfig,
    WorkItemSyncRun,
)
from app.services.flows.trigger_dispatch import dispatch_pending
from app.services.flows.trigger_outbox import emit_event
from app.services.workflow_runs.automation import EVENT_STARTED_BY_ACTION
from app.time_utils import utc_now
from tests.flow_support import tickets  # noqa: F401 - fixture
from tests.test_flows_api import FLOWS, _person
from tests.test_trigger_dispatch import CHANGED, _factory, changed_type, scheduler  # noqa: F401 - fixtures
from tests.test_trigger_loops import _flow, _states


@pytest.fixture
def queuing(db):
    calls = []

    async def run_task_now(task_id, **kwargs):
        task = await db.get(Task, task_id)
        task_run = TaskRun(task_id=task_id, started_by=task.owner_id, status="queued", trigger_type="event",
                           trigger_id=kwargs["trigger_id"], input_=kwargs["run_input"])
        db.add(task_run)
        await db.flush()
        calls.append(task_run.id)
        return {"task_run_id": task_run.id}

    return SimpleNamespace(run_task_now=run_task_now, calls=calls)


async def _ran(db, flow, task_run_id, *, status, ended_minutes_ago):
    ended = utc_now() - timedelta(minutes=ended_minutes_ago)
    task_run = await db.get(TaskRun, task_run_id)
    task_run.status, task_run.completed_at = "success", ended - timedelta(minutes=5)
    run = WorkflowRun(project_id=flow["workspace_id"], workflow_key=flow["workflow_key"], workflow_kind="phased",
                      requested_by=task_run.started_by, status=status,
                      completed_at=ended if status == "completed" else None)
    db.add(run)
    await db.flush()
    db.add(WorkflowRunEvent(run_id=run.id, kind=EVENT_STARTED_BY_ACTION,
                            detail={"task_id": flow["id"], "task_run_id": task_run_id}))
    await db.commit()
    return run, ended


@pytest.mark.asyncio
async def test_a_flow_rests_on_its_item_until_the_first_sync_after_its_run_has_come_back(
    client, db, tickets, queuing,  # noqa: F811
):
    member, headers, workspace_id = await _person(client, db, "member")
    flow = await _flow(client, db, headers, workspace_id, [{"type": "work_item.updated", "source": "jira"}])
    config = WorkItemSyncConfig(project_id=workspace_id, source_type="jira", is_active=True, name="Ops",
                                filters_json={"project_keys": ["OPS"]}, created_by=member.id)
    db.add(config)
    await db.flush()
    db.add(WorkItemSyncRun(sync_config_id=config.id, triggered_by=member.id, mode="sync", status="completed",
                           started_at=utc_now() - timedelta(days=2), completed_at=utc_now() - timedelta(days=2)))
    item = WorkItem(project_id=workspace_id, sync_config_id=config.id, source_type="jira", source_key="OPS-9",
                    source_project_key="OPS", title="Fix the login")
    db.add(item)
    await db.commit()
    item.title = "Fix the login on mobile"
    await db.commit()
    await dispatch_pending(_factory(db), scheduler=queuing)
    [task_run_id] = queuing.calls
    run, _ended = await _ran(db, flow, task_run_id, status="waiting", ended_minutes_ago=600)
    item.description = "Triage: a session cookie expires early"
    await db.commit()
    await dispatch_pending(_factory(db), scheduler=queuing)
    run.status, run.completed_at = "completed", utc_now() - timedelta(minutes=45)
    await db.commit()
    item.priority = "High"
    await db.commit()
    await dispatch_pending(_factory(db), scheduler=queuing)
    assert len(queuing.calls) == 1
    assert [state for state, _reason in await _states(db, flow["id"])] == ["started", "skipped", "skipped"]
    db.add(WorkItemSyncRun(sync_config_id=config.id, triggered_by=member.id, mode="sync", status="completed",
                           started_at=utc_now() - timedelta(minutes=30), completed_at=utc_now() - timedelta(seconds=1)))
    await db.commit()
    item.title = "Fix the login on mobile and tablet"
    await db.commit()
    await dispatch_pending(_factory(db), scheduler=queuing)
    assert len(queuing.calls) == 2


async def _started_before(db, workspace_id, flow_id, subject, hours):
    event_id = await emit_event(db, workspace_id=workspace_id, type=CHANGED, dedupe_key=f"{subject}-{hours}",
                                subject_kind="test_item", subject_id=subject)
    db.add(TriggerDelivery(project_id=workspace_id, event_id=event_id, task_id=flow_id, state="started",
                           created_at=utc_now() - timedelta(hours=hours)))
    await db.commit()


@pytest.mark.asyncio
async def test_a_flow_starting_again_and_again_on_one_item_pauses_and_tells_its_author(
    client, db, tickets, changed_type, scheduler,  # noqa: F811
):
    author, headers, workspace_id = await _person(client, db, "member")
    flow = await _flow(client, db, headers, workspace_id, [{"type": CHANGED}])
    for hours in (2, 4, 6):
        await _started_before(db, workspace_id, flow["id"], "X-1", hours)
    await emit_event(db, workspace_id=workspace_id, type=CHANGED, dedupe_key="X-1-now", subject_kind="test_item",
                     subject_id="X-1")
    await db.commit()
    await dispatch_pending(_factory(db), scheduler=scheduler)
    assert scheduler.calls == []
    state, reason = (await _states(db, flow["id"]))[-1]
    assert (state, reason.split(":")[0]) == ("refused", "possible_trigger_loop")
    read = (await client.get(f"{FLOWS}/{flow['id']}", headers=headers)).json()["flow"]
    assert (read["active"], read["paused_reason"], read["loop_threshold"]) == (False, "possible_trigger_loop", 3)
    told = (await db.execute(select(Notification).where(Notification.user_id == author.id))).scalars().all()
    assert [note.type for note in told] == ["flow_paused"] and flow["id"] in told[0].link
    assert await db.scalar(select(func.count()).select_from(AuditLog).where(
        AuditLog.action == "flow_trigger.loop_paused", AuditLog.resource_id == flow["id"])) == 1
    assert (await client.patch(f"{FLOWS}/{flow['id']}", json={"loop_threshold": 2},
                               headers=headers)).status_code == 422
    resumed = await client.patch(f"{FLOWS}/{flow['id']}", json={"active": True, "loop_threshold": 5}, headers=headers)
    assert resumed.json()["flow"]["loop_threshold"] == 5
    assert await db.scalar(select(func.count()).select_from(AuditLog).where(
        AuditLog.action == "flow.loop_threshold", AuditLog.resource_id == flow["id"])) == 1
    await emit_event(db, workspace_id=workspace_id, type=CHANGED, dedupe_key="X-1-again", subject_kind="test_item",
                     subject_id="X-1")
    await db.commit()
    await dispatch_pending(_factory(db), scheduler=scheduler)
    assert len(scheduler.calls) == 1


@pytest.mark.asyncio
async def test_many_different_items_never_trip_the_breaker(client, db, tickets, changed_type, scheduler):  # noqa: F811
    _author, headers, workspace_id = await _person(client, db, "member")
    flow = await _flow(client, db, headers, workspace_id, [{"type": CHANGED}])
    for index in range(50):
        await emit_event(db, workspace_id=workspace_id, type=CHANGED, dedupe_key=f"item-{index}",
                         subject_kind="test_item", subject_id=f"I-{index}")
        await db.commit()
    await dispatch_pending(_factory(db), scheduler=scheduler)
    assert len(scheduler.calls) == 50
    assert (await db.get(Task, flow["id"])).is_active


@pytest.mark.asyncio
async def test_each_quiet_window_change_is_checked_again_and_one_flows_failure_spares_the_others(
    client, db, tickets, changed_type, scheduler,  # noqa: F811
):
    _author, headers, workspace_id = await _person(client, db, "member")
    failing = await _flow(client, db, headers, workspace_id, [{"type": CHANGED, "quiet_minutes": 5}])
    narrowed = await _flow(client, db, headers, workspace_id, [{"type": CHANGED, "quiet_minutes": 5}])
    await emit_event(db, workspace_id=workspace_id, type=CHANGED, source="testsys", dedupe_key="q1", subject_id="Q-1")
    await emit_event(db, workspace_id=workspace_id, type=CHANGED, source="othersys", dedupe_key="q2", subject_id="Q-2")
    await db.commit()
    await dispatch_pending(_factory(db), scheduler=scheduler)
    saved = await client.put(f"{FLOWS}/{narrowed['id']}/when", headers=headers,
                             json={"when": [{"type": CHANGED, "source": "testsys", "quiet_minutes": 5}]})
    assert saved.status_code == 200, saved.text
    for delivery in (await db.execute(select(TriggerDelivery).where(TriggerDelivery.state == "waiting"))).scalars():
        delivery.created_at -= timedelta(minutes=6)
    await db.commit()
    started = scheduler.run_task_now

    async def fails_for_one(task_id, **kwargs):
        if task_id == failing["id"]:
            raise RuntimeError("the scheduler is down for this flow")
        return await started(task_id, **kwargs)

    await dispatch_pending(_factory(db), scheduler=SimpleNamespace(run_task_now=fails_for_one))
    assert [(task_id, [event["subject"]["id"] for event in kwargs["run_input"]["trigger"]["events"]])
            for task_id, kwargs in scheduler.calls] == [(narrowed["id"], ["Q-1"])]
    assert sorted(await _states(db, narrowed["id"])) == [
        ("refused", "the flow no longer starts on this change"), ("started", None)]
    assert {state for state, _reason in await _states(db, failing["id"])} == {"starting"}
