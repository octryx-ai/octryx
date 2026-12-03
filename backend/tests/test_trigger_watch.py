from __future__ import annotations

import asyncio
from datetime import timedelta

import pytest
from sqlalchemy import delete, select

from app.models import SourceWatch, TriggerEvent, UserProject, WorkItemSyncConfig
from app.services.flows import trigger_dispatch
from app.services.flows.trigger_dispatch import TriggerDispatchWorker, dispatch_pending
from app.services.flows.trigger_outbox import BULK_THRESHOLD
from app.services.flows.trigger_watch import watch_due_sources, watch_source, watchable_sources
from app.services.workflow_runs.sources.contract import register_source, unregister_source
from tests.flow_support import connect, tickets  # noqa: F401 - fixture
from tests.test_flows_api import FLOWS, _body, _person
from tests.test_trigger_dispatch import _factory, scheduler  # noqa: F401 - fixture

WATCHED = "synthetic_desk"


@pytest.fixture
def desk():
    state = {"items": [{"id": "D-1", "title": "Old request", "created_at": "2026-11-30T08:00:00Z",
                        "updated_at": "2026-11-30T08:00:00Z"}], "requests": []}

    async def adapter(_db, request):
        state["requests"].append(request)
        return {"items": state["items"], "next_cursor": None}

    register_source(WATCHED, adapter)
    yield state
    unregister_source(WATCHED)


async def _poll_again(db, workspace_id):
    for watch in (await db.execute(select(SourceWatch).where(SourceWatch.project_id == workspace_id,
                                                             SourceWatch.source_key == WATCHED))).scalars():
        watch.last_polled_at -= timedelta(minutes=16)
    await db.commit()


async def _watching_flow(client, workspace_id, headers) -> dict:
    flow = (await client.post(FLOWS, json=_body(workspace_id), headers=headers)).json()["flow"]
    bound = await client.put(f"{FLOWS}/{flow['id']}/when", json={"when": [{"type": "source.item_new",
                                                                           "source": WATCHED}]}, headers=headers)
    assert bound.status_code == 200, bound.text
    return flow


def _item(index: int) -> dict:
    return {"id": f"N-{index}", "title": "New request", "created_at": f"2026-11-30T10:{index:02d}:00Z",
            "updated_at": f"2026-11-30T10:{index:02d}:00Z"}


@pytest.mark.asyncio
async def test_a_bound_source_is_read_as_the_flows_author_and_each_newer_item_emits_once(
    client, db, tickets, desk,  # noqa: F811
):
    author, headers, workspace_id = await _person(client, db, "member")
    await connect(db, workspace_id, WATCHED)
    await _watching_flow(client, workspace_id, headers)
    assert await watch_source(db, workspace_id, WATCHED, author.id) == 0  # the first read is the baseline
    [request] = desk["requests"]
    assert (request.run, request.requester.id) == (None, author.id)
    assert await watch_source(db, workspace_id, WATCHED, author.id) == 0  # not due yet: nothing is read
    assert len(desk["requests"]) == 1
    desk["items"] = [{"id": "D-1", "title": "Old request", "created_at": "2026-11-30T08:00:00Z",
                      "updated_at": "2026-11-30T09:00:00Z"},
                     {"id": "D-2", "title": "New request", "created_at": "2026-11-30T09:30:00Z",
                      "updated_at": "2026-11-30T09:30:00Z", "raw": {"secret": "x"}}]
    await _poll_again(db, workspace_id)
    assert await watch_source(db, workspace_id, WATCHED, author.id) == 2
    events = (await db.execute(select(TriggerEvent).where(TriggerEvent.source == WATCHED).order_by(
        TriggerEvent.subject_id))).scalars().all()
    assert [(event.subject_id, event.type) for event in events] == [
        (f"{WATCHED}:D-1", "source.item_changed"), (f"{WATCHED}:D-2", "source.item_new")]
    assert "raw" not in events[1].data and events[1].external is False  # a source registered as internal
    await _poll_again(db, workspace_id)
    assert await watch_source(db, workspace_id, WATCHED, author.id) == 0  # nothing newer than the last item seen


@pytest.mark.asyncio
async def test_each_author_watches_with_their_own_access_and_only_their_flows_hear_of_it(
    client, db, tickets, desk, scheduler,  # noqa: F811
):
    first, first_headers, workspace_id = await _person(client, db, "member")
    second, second_headers, _ = await _person(client, db, "member")
    await connect(db, workspace_id, WATCHED)
    flows = {first.id: await _watching_flow(client, workspace_id, first_headers),
             second.id: await _watching_flow(client, workspace_id, second_headers)}
    await watch_due_sources(_factory(db))  # each author's baseline
    assert {request.requester.id for request in desk["requests"]} == {first.id, second.id}
    desk["items"] = [_item(0)]
    await _poll_again(db, workspace_id)
    assert await watch_due_sources(_factory(db)) == 2
    await dispatch_pending(_factory(db), scheduler=scheduler)
    started = sorted(task_id for task_id, _kwargs in scheduler.calls)
    assert started == sorted(flow["id"] for flow in flows.values())
    audiences = (await db.execute(select(TriggerEvent.audience).where(TriggerEvent.subject_id == f"{WATCHED}:N-0"))).scalars()
    assert sorted(audiences) == sorted(flows)
    desk["items"] = [_item(index) for index in range(1, BULK_THRESHOLD + 2)]
    await _poll_again(db, workspace_id)
    assert await watch_source(db, workspace_id, WATCHED, first.id) == BULK_THRESHOLD + 1
    bulk = select(TriggerEvent.bulk).where(TriggerEvent.audience == first.id, TriggerEvent.subject_id != f"{WATCHED}:N-0")
    assert set((await db.execute(bulk)).scalars()) == {True}
    await dispatch_pending(_factory(db), scheduler=scheduler)
    assert len(scheduler.calls) == 2  # a bulk edit in the source starts nothing
    await db.execute(delete(UserProject).where(UserProject.user_id == second.id))
    await db.commit()
    desk["requests"].clear()
    await _poll_again(db, workspace_id)
    await watch_due_sources(_factory(db))
    assert [request.requester.id for request in desk["requests"]] == [first.id]


@pytest.mark.asyncio
async def test_a_system_that_syncs_into_work_items_is_never_watched_and_the_interval_is_an_admins(
    client, db, tickets,  # noqa: F811
):
    member, headers, workspace_id = await _person(client, db, "member")
    _admin, admin_headers, _ = await _person(client, db, "admin")
    for key in ("jira", "jsm", "servicenow"):
        await connect(db, workspace_id, key, {"project_key": "DESK"} if key != "servicenow" else {})
    db.add(WorkItemSyncConfig(project_id=workspace_id, source_type="jira", is_active=True, name="Jira",
                              filters_json={"project_keys": ["DESK"]}, created_by=member.id))
    await db.commit()
    watchable = await watchable_sources(db, workspace_id)
    assert "jira" not in watchable and "jsm" not in watchable and "servicenow" in watchable
    settings = f"{FLOWS}/settings?workspace_id={workspace_id}"
    assert (await client.put(settings, json={"poll_minutes": 3}, headers=admin_headers)).status_code == 422
    assert (await client.put(settings, json={"poll_minutes": 30}, headers=headers)).status_code == 403
    assert (await client.put(settings, json={"poll_minutes": 30}, headers=admin_headers)).json() == {"poll_minutes": 30}
    read = (await client.get(settings, headers=headers)).json()
    assert (read["poll_minutes"], read["authors"]) == (30, "members")


@pytest.mark.asyncio
async def test_a_stream_of_commit_wakes_never_starves_the_source_watches(monkeypatch):
    worker = TriggerDispatchWorker(None)
    worker._tick = 0.05
    calls = {"watch": 0, "drain": 0}

    async def watch(_factory):
        calls["watch"] += 1

    async def drain(_factory):
        calls["drain"] += 1
        worker.wake()  # every pass commits, so the next wake is always already set

    monkeypatch.setattr(trigger_dispatch, "watch_due_sources", watch)
    monkeypatch.setattr(trigger_dispatch, "dispatch_pending", drain)
    await worker.start()
    await asyncio.sleep(0.3)
    await worker.stop()
    assert calls["drain"] > 10 and calls["watch"] >= 3


@pytest.mark.asyncio
async def test_an_item_made_in_the_same_moment_as_the_last_one_seen_is_new(client, db, tickets, desk):  # noqa: F811
    author, headers, workspace_id = await _person(client, db, "member")
    await connect(db, workspace_id, WATCHED)
    await _watching_flow(client, workspace_id, headers)
    moment = "2026-11-30T08:00:00Z"
    desk["items"] = [{"id": "D-1", "title": "First", "created_at": moment, "updated_at": moment}]
    await watch_source(db, workspace_id, WATCHED, author.id)
    desk["items"] = [*desk["items"], {"id": "D-2", "title": "Twin", "created_at": moment, "updated_at": moment}]
    await _poll_again(db, workspace_id)
    assert await watch_source(db, workspace_id, WATCHED, author.id) == 1
    twin = (await db.execute(select(TriggerEvent).where(TriggerEvent.subject_id == f"{WATCHED}:D-2"))).scalar_one()
    assert twin.type == "source.item_new"
