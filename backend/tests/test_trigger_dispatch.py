from __future__ import annotations

from types import SimpleNamespace

import pytest
from sqlalchemy import func, select

from app.models import AuditLog, Project, Task, TriggerDelivery, TriggerEvent
from app.services.flows.trigger_catalog import EventType, register_event_type, unregister_event_type
from app.services.flows.trigger_dispatch import dispatch_pending
from app.services.flows.trigger_outbox import (
    BULK_THRESHOLD,
    emit_event,
    register_row_events,
    running,
    unregister_row_events,
)
from tests.flow_support import tickets  # noqa: F401 - fixture
from tests.test_flows_api import FLOWS, _body, _person

CHANGED = "test.item.changed"


@pytest.fixture
def changed_type():
    register_event_type(EventType(CHANGED, "A test item changed", "test_item", sources=("testsys",)))
    yield
    unregister_event_type(CHANGED)


@pytest.fixture
def scheduler():
    calls = []

    async def run_task_now(task_id, **kwargs):
        calls.append((task_id, kwargs))
        return {"task_run_id": f"task-run-{len(calls)}"}

    return SimpleNamespace(run_task_now=run_task_now, calls=calls)


def _factory(db):
    class Shared:
        async def __aenter__(self):
            return db

        async def __aexit__(self, *_exc):
            return None

    return Shared


async def _flow_with_when(client, db, when) -> tuple[dict, dict, str]:
    _member, headers, workspace_id = await _person(client, db, "member")
    flow = (await client.post(FLOWS, json=_body(workspace_id), headers=headers)).json()["flow"]
    saved = await client.put(f"{FLOWS}/{flow['id']}/when", json={"when": when}, headers=headers)
    assert saved.status_code == 200, saved.text
    return saved.json()["flow"], headers, workspace_id


async def _emit(db, workspace_id, key, **data):
    event_id = await emit_event(db, workspace_id=workspace_id, type=CHANGED, source="testsys", subject_kind="test_item",
                                subject_id=key, dedupe_key=f"test:{key}", data={"id": key, **data})
    await db.commit()
    return event_id


@pytest.mark.asyncio
async def test_a_matching_change_starts_the_flow_as_its_action_and_says_so_on_the_flow(
    client, db, tickets, changed_type, scheduler,  # noqa: F811
):
    flow, headers, workspace_id = await _flow_with_when(client, db, [
        {"type": CHANGED, "source": "testsys", "filter": {"status": "Open", "text": "printer"}}])
    assert flow["when"][0]["filter"] == {"status": "Open", "text": "printer"}
    await _emit(db, workspace_id, "T-1", title="Printer on fire", status="open", raw={"secret": "x"})
    await _emit(db, workspace_id, "T-2", title="Printer on fire", status="Closed")
    assert await _emit(db, workspace_id, "T-1", title="again") is None  # the same change twice is one event
    assert await dispatch_pending(_factory(db), scheduler=scheduler) == 1
    [(task_id, started)] = scheduler.calls
    assert (task_id, started["trigger_type"]) == (flow["id"], "event")
    [event] = started["run_input"]["trigger"]["events"]
    assert (event["subject"], event["data"]["title"], "raw" in event["data"]) == (
        {"kind": "test_item", "id": "T-1"}, "Printer on fire", False)
    row = (await client.get(f"{FLOWS}/{flow['id']}", headers=headers)).json()["flow"]
    assert (row["last_trigger"]["state"], row["last_trigger"]["task_run_id"]) == ("started", "task-run-1")
    assert await db.scalar(select(func.count()).select_from(AuditLog).where(
        AuditLog.action == "flow_trigger.started", AuditLog.resource_id == flow["id"])) == 1
    pending = await db.scalar(select(func.count()).select_from(TriggerEvent).where(
        TriggerEvent.project_id == workspace_id, TriggerEvent.dispatched_at.is_(None)))
    assert pending == 0 and await dispatch_pending(_factory(db), scheduler=scheduler) == 0


@pytest.mark.asyncio
async def test_a_flows_own_run_a_paused_flow_and_the_admin_cap_never_start_it_and_say_why(
    client, db, tickets, changed_type, scheduler,  # noqa: F811
):
    from app.models import WorkflowRun

    flow, headers, workspace_id = await _flow_with_when(client, db, [{"type": CHANGED}])
    _admin, admin_headers, _ = await _person(client, db, "admin")
    own = WorkflowRun(project_id=workspace_id, workflow_key=flow["workflow_key"], workflow_kind="phased",
                      requested_by=flow.get("owner_id") or _admin.id, status="running")
    db.add(own)
    await db.commit()
    with running(own.id, db):
        await _emit(db, workspace_id, "loop")
    await dispatch_pending(_factory(db), scheduler=scheduler)
    assert scheduler.calls == []
    capped = await client.patch(f"{FLOWS}/{flow['id']}", json={"max_starts_per_hour": 1}, headers=admin_headers)
    assert capped.status_code == 200, capped.text
    assert (await client.patch(f"{FLOWS}/{flow['id']}", json={"max_starts_per_hour": 2}, headers=headers)).status_code \
        == 403
    for key in ("first", "second"):
        await _emit(db, workspace_id, key)
    await dispatch_pending(_factory(db), scheduler=scheduler)
    await client.patch(f"{FLOWS}/{flow['id']}", json={"active": False}, headers=headers)
    await _emit(db, workspace_id, "paused")
    await dispatch_pending(_factory(db), scheduler=scheduler)
    states = (await db.execute(select(TriggerDelivery.state, TriggerDelivery.reason).join(TriggerEvent).where(
        TriggerDelivery.task_id == flow["id"]).order_by(TriggerEvent.subject_id))).all()
    by_subject = dict(zip(["first", "loop", "paused", "second"], states, strict=True))
    assert by_subject["first"][0] == "started" and len(scheduler.calls) == 1
    assert by_subject["loop"][0] == "refused" and by_subject["loop"][1].startswith("loop protection: ")
    assert by_subject["second"][0] == "refused" and "per hour" in by_subject["second"][1]
    assert by_subject["paused"] == ("refused", "the flow is paused")


@pytest.mark.asyncio
async def test_a_quiet_window_collects_changes_into_one_start(client, db, tickets, changed_type, scheduler):  # noqa: F811
    from datetime import timedelta

    flow, _headers, workspace_id = await _flow_with_when(client, db, [{"type": CHANGED, "quiet_minutes": 10}])
    for key in ("A-1", "A-2"):
        await _emit(db, workspace_id, key)
    await dispatch_pending(_factory(db), scheduler=scheduler)
    assert scheduler.calls == []
    for delivery in (await db.execute(select(TriggerDelivery).where(TriggerDelivery.task_id == flow["id"]))).scalars():
        delivery.created_at -= timedelta(minutes=11)
    await db.commit()
    await dispatch_pending(_factory(db), scheduler=scheduler)
    [(_task, started)] = scheduler.calls
    assert sorted(event["subject"]["id"] for event in started["run_input"]["trigger"]["events"]) == ["A-1", "A-2"]


@pytest.mark.asyncio
async def test_row_changes_emit_in_their_own_transaction_and_a_burst_is_marked(db, tickets, changed_type):  # noqa: F811
    project = (await db.execute(select(Project).where(Project.name == "acme-orders"))).scalar_one()

    def collect(_session, row, new):
        return [] if new else [{"workspace_id": row.id, "type": CHANGED, "dedupe_key": f"cfg:{index}:{row.description}",
                                "subject_kind": "project", "subject_id": row.id} for index in range(count)]

    register_row_events(Project, collect)
    try:
        count = 1
        project.description = "rolled back"
        await db.flush()
        await db.rollback()
        assert await db.scalar(select(func.count()).select_from(TriggerEvent)) == 0
        project = (await db.execute(select(Project).where(Project.name == "acme-orders"))).scalar_one()
        count = BULK_THRESHOLD + 1
        project.description = "a burst"
        await db.commit()
        flags = (await db.execute(select(TriggerEvent.bulk))).scalars().all()
        assert len(flags) == BULK_THRESHOLD + 1 and all(flags)
    finally:
        unregister_row_events(Project, collect)


@pytest.mark.asyncio
async def test_only_a_bindable_type_is_taken_and_only_by_who_may_change_the_flow(
    client, db, tickets, changed_type,  # noqa: F811
):
    _member, headers, workspace_id = await _person(client, db, "member")
    _other, other_headers, _ = await _person(client, db, "member")
    flow = (await client.post(FLOWS, json=_body(workspace_id), headers=headers)).json()["flow"]
    types = (await client.get(f"{FLOWS}/when-types?workspace_id={workspace_id}", headers=headers)).json()["types"]
    assert CHANGED in [item["type"] for item in types]
    unknown = await client.put(f"{FLOWS}/{flow['id']}/when", json={"when": [{"type": "nope"}]}, headers=headers)
    assert (unknown.status_code, unknown.json()["detail"]["code"]) == (422, "flow_when_type_unknown")
    bad_filter = await client.put(f"{FLOWS}/{flow['id']}/when", json={"when": [{"type": CHANGED,
                                                                                 "filter": {"colour": "red"}}]},
                                  headers=headers)
    assert bad_filter.status_code == 422
    other = await client.put(f"{FLOWS}/{flow['id']}/when", json={"when": [{"type": CHANGED}]}, headers=other_headers)
    assert other.status_code == 403
    assert (await db.get(Task, flow["id"])).config["flow"].get("when") is None
