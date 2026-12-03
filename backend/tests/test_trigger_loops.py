from __future__ import annotations

from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy import func, select

from app.models import (
    TriggerDelivery,
    TriggerEvent,
    WorkflowRun,
    WorkflowRunSession,
    WorkItem,
    WorkItemSyncConfig,
    WorkItemSyncRun,
)
from app.services.flows.trigger_dispatch import dispatch_pending
from app.services.flows.trigger_outbox import emit_event, tool_call_cause
from app.services.secure_work.jira.jira_item_upsert import upsert_jira_work_item
from app.services.workflow_runs.records import new_chat_session
from tests.flow_support import tickets  # noqa: F401 - fixture
from tests.test_flows_api import FLOWS, _body, _person
from tests.test_trigger_dispatch import CHANGED, _factory, changed_type, scheduler  # noqa: F401 - fixtures


async def _flow(client, db, headers, workspace_id, when) -> dict:
    flow = (await client.post(FLOWS, json=_body(workspace_id), headers=headers)).json()["flow"]
    saved = await client.put(f"{FLOWS}/{flow['id']}/when", json={"when": when}, headers=headers)
    assert saved.status_code == 200, saved.text
    return saved.json()["flow"]


async def _states(db, flow_id) -> list[tuple[str, str | None]]:
    return (await db.execute(select(TriggerDelivery.state, TriggerDelivery.reason).where(
        TriggerDelivery.task_id == flow_id).order_by(TriggerDelivery.created_at))).all()


def _ticket(workspace_id, **fields) -> dict:
    return {"project_id": workspace_id, "source_type": "jira", "source_instance": "default", "source_key": "OPS-9",
            "source_project_key": "OPS", "title": "Fix the login", "description": "v1", "source_status": "Open",
            "last_source_updated_at": datetime(2026, 12, 1, 8, 0), **fields}


@pytest.mark.asyncio
async def test_the_syncs_write_back_of_the_flows_own_work_never_restarts_it(client, db, tickets, scheduler):  # noqa: F811
    author, headers, workspace_id = await _person(client, db, "member")
    flow = await _flow(client, db, headers, workspace_id, [{"type": "work_item.updated", "source": "jira"}])
    await upsert_jira_work_item(db, _ticket(workspace_id), actor_id=author.id)
    await db.commit()
    await upsert_jira_work_item(db, _ticket(workspace_id, title="Fix the login on mobile",
                                            last_source_updated_at=datetime(2026, 12, 1, 9, 0)), actor_id=author.id)
    await db.commit()
    await dispatch_pending(_factory(db), scheduler=scheduler)
    assert len(scheduler.calls) == 1
    updated = select(func.count()).select_from(TriggerEvent).where(TriggerEvent.type == "work_item.updated")
    before = await db.scalar(updated)
    await upsert_jira_work_item(db, _ticket(workspace_id, title="Fix the login on mobile",
                                            last_source_updated_at=datetime(2026, 12, 1, 9, 5)), actor_id=author.id)
    await db.commit()
    assert await db.scalar(updated) == before
    await upsert_jira_work_item(db, _ticket(workspace_id, title="Fix the login on mobile", description="v2",
                                            last_source_updated_at=datetime(2026, 12, 1, 9, 10)), actor_id=author.id)
    await db.commit()
    await dispatch_pending(_factory(db), scheduler=scheduler)
    assert len(scheduler.calls) == 1
    assert (await _states(db, flow["id"]))[-1][0] == "skipped"
    assert "working on that item" in (await _states(db, flow["id"]))[-1][1]


@pytest.mark.asyncio
async def test_a_device_phase_that_updates_the_triggering_item_never_retriggers_its_flow(
    client, db, tickets, scheduler,  # noqa: F811
):
    author, headers, workspace_id = await _person(client, db, "member")
    flow = await _flow(client, db, headers, workspace_id, [{"type": "work_item.status_changed"}])
    item = WorkItem(project_id=workspace_id, source_type="platform", source_key="W-1", title="Ship it")
    run = WorkflowRun(project_id=workspace_id, workflow_key=flow["workflow_key"], workflow_kind="phased",
                      requested_by=author.id, status="running")
    db.add_all([item, run])
    await db.flush()
    session = await new_chat_session(db, author, workspace_id)
    db.add(WorkflowRunSession(run_id=run.id, session_id=session.id, role="main", active=True))
    await db.commit()
    # The device engine's tool call names only its chat session; the registry maps it to the run it works for.
    async with tool_call_cause(SimpleNamespace(db=db, session_id=session.id)):
        async with db.begin_nested():
            pass
        await (await db.begin_nested()).rollback()
        item.work_state = "in_progress"
    await db.commit()  # savepoints inside the call and a flush after it keep the call's cause
    event = (await db.execute(select(TriggerEvent).where(TriggerEvent.subject_id == item.id,
                                                         TriggerEvent.type == "work_item.status_changed"))).scalar_one()
    assert (event.caused_by_run, event.caused_by_session) == (run.id, session.id)
    await emit_event(db, workspace_id=workspace_id, type="work_item.status_changed", source="octryx",
                     subject_kind="work_item", subject_id="other", dedupe_key="session-only",
                     data={"status": "done"}, caused_by_session=session.id)
    await db.commit()
    await dispatch_pending(_factory(db), scheduler=scheduler)
    assert scheduler.calls == []
    assert [state for state, _reason in await _states(db, flow["id"])] == ["refused", "refused"]


@pytest.mark.asyncio
async def test_a_redelivered_event_reaches_the_flows_it_missed_once(client, db, tickets, changed_type, scheduler):  # noqa: F811
    _author, headers, workspace_id = await _person(client, db, "member")
    first = await _flow(client, db, headers, workspace_id, [{"type": CHANGED}])
    second = await _flow(client, db, headers, workspace_id, [{"type": CHANGED}])
    event_id = await emit_event(db, workspace_id=workspace_id, type=CHANGED, dedupe_key="again", subject_id="X-1")
    db.add(TriggerDelivery(project_id=workspace_id, event_id=event_id, task_id=first["id"], state="started"))
    stuck = await emit_event(db, workspace_id=workspace_id, type=CHANGED, dedupe_key="stuck", subject_id="X-2")
    db.add(TriggerDelivery(project_id=workspace_id, event_id=stuck, task_id=second["id"], state="starting",
                           created_at=datetime(2026, 1, 1), updated_at=datetime(2026, 1, 1)))
    await db.commit()
    for _ in range(2):
        await dispatch_pending(_factory(db), scheduler=scheduler)
    assert [task_id for task_id, _kwargs in scheduler.calls] == [second["id"], first["id"]]
    interrupted = (await db.execute(select(TriggerDelivery).where(TriggerDelivery.event_id == stuck,
                                                                  TriggerDelivery.task_id == second["id"]))).scalar_one()
    assert (interrupted.state, interrupted.reason) == ("refused", "the start was interrupted")
    assert await db.scalar(select(func.count()).select_from(TriggerEvent).where(
        TriggerEvent.project_id == workspace_id, TriggerEvent.dispatched_at.is_(None))) == 0


@pytest.mark.asyncio
async def test_a_first_import_after_a_failed_first_run_starts_nothing(client, db, tickets, scheduler):  # noqa: F811
    from app.time_utils import utc_now

    member, headers, workspace_id = await _person(client, db, "member")
    await _flow(client, db, headers, workspace_id, [{"type": "work_item.created", "source": "jira"}])
    config = WorkItemSyncConfig(project_id=workspace_id, source_type="jira", is_active=True, name="Ops",
                                filters_json={"project_keys": ["OPS"]}, created_by=member.id, last_sync_at=utc_now())
    db.add(config)
    await db.flush()
    db.add(WorkItemSyncRun(sync_config_id=config.id, triggered_by=member.id, mode="sync", status="failed"))
    db.add(WorkItem(project_id=workspace_id, sync_config_id=config.id, source_type="jira", source_key="OPS-1",
                    source_project_key="OPS", title="Old ticket"))
    await db.commit()
    await dispatch_pending(_factory(db), scheduler=scheduler)
    assert scheduler.calls == []
    db.add(WorkItemSyncRun(sync_config_id=config.id, triggered_by=member.id, mode="sync", status="completed"))
    await db.commit()  # an earlier run that completed, not the one importing now
    db.add(WorkItem(project_id=workspace_id, sync_config_id=config.id, source_type="jira", source_key="OPS-2",
                    source_project_key="OPS", title="New ticket"))
    await db.commit()
    await dispatch_pending(_factory(db), scheduler=scheduler)
    assert len(scheduler.calls) == 1


@pytest.mark.asyncio
async def test_a_quiet_window_starts_at_most_fifty_changes_at_once(client, db, tickets, changed_type, scheduler):  # noqa: F811
    from app.services.flows.trigger_delivery import MAX_EVENTS_PER_START

    _author, headers, workspace_id = await _person(client, db, "member")
    flow = await _flow(client, db, headers, workspace_id, [{"type": CHANGED, "quiet_minutes": 5}])
    for index in range(MAX_EVENTS_PER_START + 1):
        await emit_event(db, workspace_id=workspace_id, type=CHANGED, dedupe_key=f"c{index}", subject_id=f"C-{index}")
        await db.commit()
    for _ in range(2):
        await dispatch_pending(_factory(db), scheduler=scheduler)
        for delivery in (await db.execute(select(TriggerDelivery).where(
                TriggerDelivery.task_id == flow["id"], TriggerDelivery.state == "waiting"))).scalars():
            delivery.created_at -= timedelta(minutes=6)
        await db.commit()
    await dispatch_pending(_factory(db), scheduler=scheduler)
    sizes = [len(kwargs["run_input"]["trigger"]["events"]) for _task, kwargs in scheduler.calls]
    assert sizes == [MAX_EVENTS_PER_START, 1]
    first = scheduler.calls[0][1]
    assert first["trigger_id"] == first["run_input"]["trigger"]["events"][-1]["id"]
