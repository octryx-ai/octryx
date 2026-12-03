from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app.models import AuditLog, SourceWatch, Task, TriggerDelivery, TriggerEvent, WorkflowRun, WorkItemSyncConfig
from app.services.flows.trigger_dispatch import dispatch_pending
from app.services.flows.trigger_watch import watch_due_sources, watch_source
from app.services.workflow_runs.platform import dispatch
from app.services.workflow_runs.sources.contract import (
    SourceContractError,
    SourceRequest,
    minutes_ago,
    register_source,
    unregister_source,
)
from app.services.workflow_runs.sources.jira import connector_answer
from tests.flow_support import connect, tickets  # noqa: F401 - fixture
from tests.test_flows_api import FLOWS, _body, _person
from tests.test_trigger_dispatch import _factory, scheduler  # noqa: F401 - fixture
from tests.test_trigger_watch import WATCHED, _item, _poll_again, _watching_flow, desk  # noqa: F401 - fixture


async def _watches(db, workspace_id, key=WATCHED) -> list[SourceWatch]:
    return list((await db.execute(select(SourceWatch).where(SourceWatch.project_id == workspace_id,
                                                            SourceWatch.source_key == key))).scalars())


def _iso(moment: datetime) -> str:
    return moment.isoformat().replace("+00:00", "Z")


@pytest.mark.asyncio
async def test_a_title_read_with_the_authors_access_shows_to_the_author_only(
    client, db, tickets, desk, scheduler,  # noqa: F811
):
    author, author_headers, workspace_id = await _person(client, db, "member")
    _other, other_headers, _ = await _person(client, db, "member")
    await connect(db, workspace_id, WATCHED)
    flow = await _watching_flow(client, workspace_id, author_headers)
    await watch_source(db, workspace_id, WATCHED, author.id)
    desk["items"] = [_item(0)]
    await _poll_again(db, workspace_id)
    assert await watch_source(db, workspace_id, WATCHED, author.id) == 1
    await dispatch_pending(_factory(db), scheduler=scheduler)

    async def seen(headers):
        listed = (await client.get(FLOWS, params={"workspace_id": workspace_id}, headers=headers)).json()["flows"]
        return next(item for item in listed if item["id"] == flow["id"])["last_trigger"]

    assert (await seen(author_headers))["title"] == "New request"
    other = await seen(other_headers)
    assert other["title"] is None and other["type"] == "source.item_new" and other["state"] == "started"


@pytest.mark.asyncio
async def test_an_item_just_after_the_mark_is_read_although_the_source_counts_since_in_whole_minutes(
    client, db, tickets,  # noqa: F811
):
    author, headers, workspace_id = await _person(client, db, "member")
    mark = datetime.now(UTC) - timedelta(minutes=10, seconds=45)
    state = {"items": [{"id": "A", "title": "Marked", "created_at": _iso(mark), "updated_at": _iso(mark)}]}

    async def floored(_db, request):
        since = datetime.now(UTC) - timedelta(minutes=minutes_ago(request.query.get("since")) or 0)
        return {"items": [item for item in state["items"] if datetime.fromisoformat(
            item["updated_at"].replace("Z", "+00:00")) >= since or not request.query.get("since")]}

    register_source(WATCHED, floored)
    try:
        await connect(db, workspace_id, WATCHED)
        await _watching_flow(client, workspace_id, headers)
        await watch_source(db, workspace_id, WATCHED, author.id)
        later = mark + timedelta(seconds=30)
        state["items"].append({"id": "B", "title": "Just after", "created_at": _iso(later), "updated_at": _iso(later)})
        await _poll_again(db, workspace_id)
        assert await watch_source(db, workspace_id, WATCHED, author.id) == 1
    finally:
        unregister_source(WATCHED)


@pytest.mark.asyncio
async def test_a_sync_turned_on_after_binding_stops_the_watch_and_a_returning_watch_starts_from_a_fresh_baseline(
    client, db, tickets, desk,  # noqa: F811
):
    author, headers, workspace_id = await _person(client, db, "member")
    await connect(db, workspace_id, WATCHED)
    flow = await _watching_flow(client, workspace_id, headers)
    await watch_due_sources(_factory(db))
    assert len(await _watches(db, workspace_id)) == 1
    task = await db.get(Task, flow["id"])
    task.is_active = False
    await db.commit()
    await watch_due_sources(_factory(db))
    assert await _watches(db, workspace_id) == []  # a paused flow's watch is forgotten
    task.is_active = True
    await db.commit()
    desk["items"] = [_item(index) for index in range(5)]
    assert await watch_due_sources(_factory(db)) == 0  # back again: a fresh baseline, not every change since
    sync = WorkItemSyncConfig(project_id=workspace_id, source_type=WATCHED, is_active=True, name="Desk",
                              filters_json={}, created_by=author.id)
    db.add(sync)
    await db.commit()
    desk["requests"].clear()
    await _poll_again(db, workspace_id)
    await watch_due_sources(_factory(db))
    assert desk["requests"] == [] and await _watches(db, workspace_id) == []


@pytest.mark.asyncio
async def test_a_flow_watching_octryx_never_restarts_on_its_own_run_but_starts_on_another_flows(
    client, db, tickets, scheduler,  # noqa: F811
):
    author, headers, workspace_id = await _person(client, db, "member")
    await connect(db, workspace_id, "octryx")
    flow = (await client.post(FLOWS, json=_body(workspace_id), headers=headers)).json()["flow"]
    bound = await client.put(f"{FLOWS}/{flow['id']}/when", json={"when": [{"type": "source.item_new",
                                                                           "source": "octryx"}]}, headers=headers)
    assert bound.status_code == 200, bound.text
    await watch_source(db, workspace_id, "octryx", author.id)
    for key in (flow["workflow_key"], "another-flow"):
        db.add(WorkflowRun(project_id=workspace_id, workflow_key=key, workflow_kind="phased",
                           requested_by=author.id, status="completed", title=f"Run of {key}"))
    await db.commit()
    for watch in await _watches(db, workspace_id, "octryx"):
        watch.last_polled_at -= timedelta(minutes=16)
    await db.commit()
    assert await watch_source(db, workspace_id, "octryx", author.id) == 2
    await dispatch_pending(_factory(db), scheduler=scheduler)
    rows = (await db.execute(select(WorkflowRun.workflow_key, TriggerDelivery.state).join(
        TriggerEvent, TriggerEvent.id == TriggerDelivery.event_id).join(
        WorkflowRun, WorkflowRun.id == TriggerEvent.caused_by_run).where(
        TriggerDelivery.task_id == flow["id"]))).all()
    assert sorted(rows) == [("another-flow", "started"), (flow["workflow_key"], "refused")]
    subjects = (await db.execute(select(TriggerEvent.subject_id).where(TriggerEvent.source == "octryx"))).scalars()
    assert all(subject.startswith("octryx:") for subject in subjects)


@pytest.mark.asyncio
async def test_a_failing_source_records_only_a_code_and_waits_its_interval(client, db, tickets):  # noqa: F811
    author, headers, workspace_id = await _person(client, db, "member")
    failures = [RuntimeError("adapter bug"), SourceContractError("source_unavailable", "remote said: token abc")]

    async def failing(_db, _request):
        raise failures[0]

    register_source(WATCHED, failing)
    try:
        await connect(db, workspace_id, WATCHED)
        await _watching_flow(client, workspace_id, headers)
        for expected in ("RuntimeError", "source_unavailable"):
            assert await watch_source(db, workspace_id, WATCHED, author.id) == 0
            [watch] = await _watches(db, workspace_id)
            assert watch.last_error == expected and watch.last_polled_at is not None
            failures.pop(0)
            await _poll_again(db, workspace_id)
    finally:
        unregister_source(WATCHED)


@pytest.mark.asyncio
async def test_a_read_that_needs_an_approval_is_refused_before_it_runs(db, monkeypatch):
    async def config(_project_id, _db):
        return {"approval_policy": {"mode": "add", "require_for_tools": ["jira_search"]}}

    async def executed(*_args):
        raise AssertionError("a read needing an approval never runs")

    monkeypatch.setattr(dispatch, "get_project_config", config)
    monkeypatch.setattr(dispatch, "_executed", executed)
    request = SourceRequest("workspace-1", {}, None, {}, requester=SimpleNamespace(id="person-1"))
    with pytest.raises(SourceContractError) as refused:
        await connector_answer(db, request, "jira_search", {})
    assert refused.value.code == "source_needs_approval"


@pytest.mark.asyncio
async def test_a_change_to_the_flow_settings_is_audited(client, db, tickets):  # noqa: F811
    admin, headers, workspace_id = await _person(client, db, "admin")
    changed = await client.put(f"{FLOWS}/settings", params={"workspace_id": workspace_id},
                               json={"poll_minutes": 30}, headers=headers)
    assert changed.status_code == 200, changed.text
    audit = (await db.execute(select(AuditLog).where(AuditLog.action == "flow_settings.changed",
                                                     AuditLog.project_id == workspace_id))).scalar_one()
    assert (audit.user_id, audit.details) == (admin.id, {"poll_minutes": 30})
