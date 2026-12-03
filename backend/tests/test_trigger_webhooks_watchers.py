from __future__ import annotations

import uuid

import pytest
from sqlalchemy import select

from app.models import Project, TriggerEvent, User
from tests.flow_support import tickets  # noqa: F401 - fixture
from tests.phased_workflow_fixtures import join_workspace
from tests.support.connector_watchers_support import _create_rule, _create_watcher
from tests.test_trigger_dispatch import scheduler  # noqa: F401 - fixture

UPDATED = "connector.jira-cloud.jira.issue.updated"


async def _workspace(db) -> str:
    admin = (await db.execute(select(User).where(User.username == "admin"))).scalar_one()
    project = Project(name=f"watch-{uuid.uuid4().hex[:8]}")
    db.add(project)
    await db.flush()
    await join_workspace(db, admin, project.id)
    await db.commit()
    return project.id


async def _call(client, watcher: dict, secret: str, external_id: str):
    return await client.post(f"/api/v1/connector-watchers/{watcher['id']}/webhook", headers={
        "X-Watcher-Secret": secret}, json={"event_type": "jira.issue.updated", "external_id": external_id,
                                           "actor": "reporter-1", "body": "raw text never in the event"})


@pytest.mark.asyncio
async def test_a_watcher_call_with_its_secret_is_one_connector_event_and_a_wrong_secret_none(
    client, db, auth_headers,
):
    workspace_id = await _workspace(db)
    watcher = await _create_watcher(client, auth_headers, project_id=workspace_id)

    assert (await _call(client, watcher, "wrong", "OCX-9")).status_code == 401
    accepted = await _call(client, watcher, "test-secret", "OCX-1")
    assert accepted.status_code == 200, accepted.text
    again = await _call(client, watcher, "test-secret", "OCX-1")
    assert again.json()["status"] == "duplicate"

    [event] = (await db.execute(select(TriggerEvent).where(TriggerEvent.source == watcher["id"]))).scalars().all()
    assert (event.type, event.verified, event.external, event.project_id) == (UPDATED, "secret", True, workspace_id)
    assert (event.data["id"], event.data["kind"], event.data["watcher_event_id"]) == (
        "OCX-1", "jira.issue.updated", accepted.json()["id"])
    assert "raw text never in the event" not in str(event.data)


@pytest.mark.asyncio
async def test_a_watchers_events_and_its_start_rules_are_bindable_when_types(client, db, auth_headers):
    workspace_id = await _workspace(db)
    watcher = await _create_watcher(client, auth_headers, project_id=workspace_id)
    await _create_rule(client, auth_headers, name="Start on new issues", event_types=["jira.issue.created"],
                       actions=[{"type": "start_workflow"}], conditions={"all": []})
    listed = await client.get("/api/v1/team-flows/when-types", params={"workspace_id": workspace_id},
                              headers=auth_headers)
    assert listed.status_code == 200, listed.text
    offered = {item["type"]: item for item in listed.json()["types"]}
    assert offered[UPDATED]["sources"] == [watcher["id"]] and offered[UPDATED]["external"] is True
    assert offered["connector.jira-cloud.jira.issue.created"]["sources"] == [watcher["id"]]


async def _issue_call(client, watcher: dict, external_id: str, issue: str):
    return await client.post(f"/api/v1/connector-watchers/{watcher['id']}/webhook", headers={
        "X-Watcher-Secret": "test-secret"}, json={"event_type": "jira.issue.updated", "external_id": external_id,
                                                  "issue_key": issue, "issue": {"key": issue}})


@pytest.mark.asyncio
async def test_a_watched_objects_events_share_one_subject_and_a_watcher_starts_flows_under_its_hourly_bound(
    client, db, auth_headers, tickets, scheduler,  # noqa: F811
):
    from app.models import ConnectorWatcher
    from app.services.flows.trigger_dispatch import dispatch_pending
    from tests.test_flows_api import FLOWS, _body, _person
    from tests.test_trigger_dispatch import _factory
    from tests.test_trigger_loops import _states

    _member, headers, workspace_id = await _person(client, db, "member")
    watcher = await _create_watcher(client, auth_headers, project_id=workspace_id)
    flow = (await client.post(FLOWS, json=_body(workspace_id), headers=headers)).json()["flow"]
    saved = await client.put(f"{FLOWS}/{flow['id']}/when", headers=headers, json={"when": [
        {"type": UPDATED, "source": watcher["id"]}]})
    assert saved.status_code == 200, saved.text
    row = await db.get(ConnectorWatcher, watcher["id"])
    row.webhook_json = {**dict(row.webhook_json or {}), "max_starts_per_hour": 2}
    await db.commit()

    for external_id, issue in (("c-1", "OCX-7"), ("c-2", "OCX-7"), ("c-3", "OCX-8"), ("c-4", "OCX-9")):
        assert (await _issue_call(client, watcher, external_id, issue)).status_code == 200
    subjects = [event.subject_id for event in (await db.execute(select(TriggerEvent).where(
        TriggerEvent.source == watcher["id"]).order_by(TriggerEvent.created_at))).scalars()]
    assert subjects == ["work_item:OCX-7", "work_item:OCX-7", "work_item:OCX-8", "work_item:OCX-9"]

    await dispatch_pending(_factory(db), scheduler=scheduler)
    states = await _states(db, flow["id"])
    assert [state for state, _reason in states] == ["started", "skipped", "started", "refused"]
    assert "working on that item" in states[1][1]
    assert states[3][1] == "its connector watcher reached the starts per hour it allows"
    assert len(scheduler.calls) == 2
