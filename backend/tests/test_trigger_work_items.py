from __future__ import annotations

import pytest
from sqlalchemy import select

from app.models import TriggerEvent, WorkItem, WorkItemSyncConfig
from app.services.flows.trigger_dispatch import dispatch_pending
from tests.flow_support import connect, tickets  # noqa: F401 - fixture
from tests.test_flows_api import FLOWS, _body, _person
from tests.test_trigger_dispatch import _factory, scheduler  # noqa: F401 - fixture


async def _events(db, workspace_id) -> list[TriggerEvent]:
    return (await db.execute(select(TriggerEvent).where(TriggerEvent.project_id == workspace_id).order_by(
        TriggerEvent.created_at, TriggerEvent.type))).scalars().all()


@pytest.mark.asyncio
async def test_every_writer_of_a_work_item_emits_its_change_with_the_system_it_came_from(
    client, db, tickets,  # noqa: F811
):
    _member, _headers, workspace_id = await _person(client, db, "member")
    await connect(db, workspace_id, "jsm", {"project_key": "DESK"})
    item = WorkItem(project_id=workspace_id, source_type="jira", source_key="DESK-7", source_project_key="DESK",
                    title="Printer on fire", issue_type="Service request", source_status="Open",
                    reporter="Acme customer")
    team = WorkItem(project_id=workspace_id, source_type="jira", source_key="OPS-1", source_project_key="OPS",
                    title="Our own task", source_status="To Do")
    db.add_all([item, team])
    await db.commit()
    created = {event.subject_id: event for event in await _events(db, workspace_id)}
    desk = created[item.id]
    assert (desk.type, desk.source, desk.external, desk.data["customer"], desk.data["kind"]) == (
        "work_item.created", "jsm", True, "Acme customer", "Service request")
    assert (created[team.id].source, created[team.id].external, created[team.id].data["customer"]) == (
        "jira", False, None)
    item.source_status, item.assignee = "Waiting for support", "dana"
    item.task_list = [{"id": "t1", "text": "bookkeeping"}]
    await db.commit()
    changes = [event for event in await _events(db, workspace_id) if event.subject_id == item.id][1:]
    assert sorted(event.type for event in changes) == ["work_item.assigned", "work_item.status_changed"]
    status = next(event for event in changes if event.type == "work_item.status_changed")
    assert (status.data["status"], status.data["previous"]) == ("Waiting for support", {"status": "Open"})
    item.source_status = "Waiting for support"  # no change, no event
    await db.commit()
    assert len(await _events(db, workspace_id)) == 4


@pytest.mark.asyncio
async def test_an_initial_import_starts_nothing_and_a_later_desk_request_starts_the_bound_flow(
    client, db, tickets, scheduler,  # noqa: F811
):
    member, headers, workspace_id = await _person(client, db, "member")
    await connect(db, workspace_id, "jsm", {"project_key": "DESK"})
    flow = (await client.post(FLOWS, json=_body(workspace_id), headers=headers)).json()["flow"]
    bound = await client.put(f"{FLOWS}/{flow['id']}/when", json={"when": [
        {"type": "work_item.created", "source": "jsm", "filter": {"kind": "Service request"}}]}, headers=headers)
    assert bound.status_code == 200, bound.text
    config = WorkItemSyncConfig(project_id=workspace_id, source_type="jira", is_active=True, name="Desk",
                                filters_json={"project_keys": ["DESK"]}, created_by=member.id)
    db.add(config)
    await db.flush()
    db.add(WorkItem(project_id=workspace_id, sync_config_id=config.id, source_type="jira", source_key="DESK-1",
                    source_project_key="DESK", title="Old request", issue_type="Service request"))
    await db.commit()
    await dispatch_pending(_factory(db), scheduler=scheduler)
    assert scheduler.calls == []
    row = (await client.get(f"{FLOWS}/{flow['id']}", headers=headers)).json()["flow"]
    assert row["last_trigger"]["state"] == "skipped" and "sync burst" in row["last_trigger"]["reason"]
    from app.models import WorkItemSyncRun

    db.add(WorkItemSyncRun(sync_config_id=config.id, triggered_by=member.id, mode="sync", status="completed"))
    await db.commit()
    db.add(WorkItem(project_id=workspace_id, sync_config_id=config.id, source_type="jira", source_key="DESK-2",
                    source_project_key="DESK", title="New request", issue_type="Service request",
                    reporter="Acme customer"))
    await db.commit()
    await dispatch_pending(_factory(db), scheduler=scheduler)
    [(task_id, started)] = scheduler.calls
    [event] = started["run_input"]["trigger"]["events"]
    assert (task_id, event["data"]["id"], event["external"]) == (flow["id"], "DESK-2", True)


def test_a_change_whose_data_has_an_odd_shape_simply_does_not_match():
    from types import SimpleNamespace

    from app.services.flows.trigger_match import matches

    binding = {"type": "plugin.ticket", "filter": {"status_from": "open", "status": "done"}}
    for data in ({"previous": "open", "status": "done"}, {"previous": ["open"]}, "raw text", None):
        assert not matches(binding, SimpleNamespace(type="plugin.ticket", source="", data=data))
    assert matches({"type": "plugin.ticket", "filter": "status"}, SimpleNamespace(
        type="plugin.ticket", source="", data={"truncated": True}))


@pytest.mark.asyncio
async def test_a_flush_before_the_request_has_its_viewer_still_labels_its_events(db):
    from app.models import Project, WorkflowRun
    from app.services.data_access import reading_as
    from app.services.flows import trigger_octryx
    from tests.test_trigger_octryx import _workspace

    admin, workspace_id = await _workspace(db)
    project = await db.get(Project, workspace_id)
    project.config = {**dict(project.config or {}), "flows": {"sources": {"jsm": {"project_key": "HELP"}}}}
    item = WorkItem(project_id=workspace_id, source_type="jira", source_instance="default", source_key="HELP-1",
                    source_project_key="HELP", title="Printer down", source_status="Open")
    db.add(item)
    await db.flush()
    run = WorkflowRun(project_id=workspace_id, workflow_kind="phased", workflow_key="deploy-check",
                      requested_by=admin.id, status="running", work_item_id=item.id)
    db.add(run)
    await db.commit()
    item.source_status, run.status = "Waiting for customer", "failed"
    db.expunge(project)  # the flush must read the Workspace itself, as in a request's first flush
    with reading_as(None):
        await db.commit()
    changed, failed = [(await db.execute(select(TriggerEvent).where(
        TriggerEvent.project_id == workspace_id, TriggerEvent.type == type_))).scalar_one()
        for type_ in ("work_item.status_changed", trigger_octryx.RUN_FAILED)]
    assert (changed.source, changed.external, failed.external) == ("jsm", True, True)
