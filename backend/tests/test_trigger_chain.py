from __future__ import annotations

import pytest
from sqlalchemy import select

from app.models import AuditLog, TriggerDelivery, WorkflowRun
from app.services.flows.trigger_dispatch import dispatch_pending
from tests.flow_support import tickets  # noqa: F401 - fixture
from tests.test_flows_api import _person
from tests.test_trigger_dispatch import _factory, scheduler  # noqa: F401 - fixture
from tests.test_trigger_loops import _flow, _states


async def _run(db, workspace_id, flow, author, *, chain=None, parent=None, key=None) -> WorkflowRun:
    run = WorkflowRun(project_id=workspace_id, workflow_key=key or flow["workflow_key"], workflow_kind="phased",
                      requested_by=author.id, status="running", parent_run_id=parent.id if parent else None,
                      context={"trigger_chain": chain} if chain else {})
    db.add(run)
    await db.commit()
    return run


async def _end(db, run: WorkflowRun, status: str) -> None:
    run.status, run.pause_reason = status, "device_unreachable" if status == "paused" else None
    await db.commit()


def _started_chain(scheduler, flow) -> list[dict]:  # noqa: F811
    [chain] = [kwargs["run_input"]["trigger"]["chain"] for task_id, kwargs in scheduler.calls if task_id == flow["id"]]
    return chain


@pytest.mark.asyncio
async def test_two_flows_on_a_pause_start_each_other_once_then_stop(client, db, tickets, scheduler):  # noqa: F811
    author, headers, workspace_id = await _person(client, db, "member")
    first = await _flow(client, db, headers, workspace_id, [{"type": "octryx.run.paused"}])
    second = await _flow(client, db, headers, workspace_id, [{"type": "octryx.run.paused"}])
    await _end(db, await _run(db, workspace_id, first, author), "paused")
    await dispatch_pending(_factory(db), scheduler=scheduler)
    assert [task_id for task_id, _kwargs in scheduler.calls] == [second["id"]]

    chain = _started_chain(scheduler, second)
    assert [link["flow"] for link in chain] == [first["workflow_key"]]
    await _end(db, await _run(db, workspace_id, second, author, chain=chain), "paused")
    await dispatch_pending(_factory(db), scheduler=scheduler)
    assert len(scheduler.calls) == 1
    state, reason = (await _states(db, first["id"]))[-1]
    assert state == "refused" and reason == "loop protection: this flow already ran in the chain of changes that led here"
    audited = (await db.execute(select(AuditLog.details).where(AuditLog.action == "flow_trigger.refused",
                                                               AuditLog.resource_id == first["id"]))).scalars().all()
    assert [details["code"] for details in audited] == ["trigger_chain_too_deep"] * 2  # its own pause, then B's


@pytest.mark.asyncio
async def test_a_handoff_childs_pause_never_restarts_its_parent_flow(client, db, tickets, scheduler):  # noqa: F811
    author, headers, workspace_id = await _person(client, db, "member")
    parent_flow = await _flow(client, db, headers, workspace_id, [{"type": "octryx.run.paused"}])
    parent = await _run(db, workspace_id, parent_flow, author)
    child = await _run(db, workspace_id, parent_flow, author, parent=parent, key="handoff-child")
    await _end(db, child, "paused")
    await dispatch_pending(_factory(db), scheduler=scheduler)
    assert scheduler.calls == []
    [(state, reason)] = await _states(db, parent_flow["id"])
    assert state == "refused" and reason.startswith("loop protection: ")


@pytest.mark.asyncio
async def test_a_chain_of_six_different_flows_stops_at_the_sixth(client, db, tickets, scheduler):  # noqa: F811
    author, headers, workspace_id = await _person(client, db, "member")
    flows = [await _flow(client, db, headers, workspace_id, [])]
    for _ in range(5):
        flows.append(await _flow(client, db, headers, workspace_id, [
            {"type": "octryx.run.failed", "filter": {"kind": flows[-1]["workflow_key"]}}]))
    chain = None
    for at, flow in enumerate(flows[:5]):
        await _end(db, await _run(db, workspace_id, flow, author, chain=chain), "failed")
        await dispatch_pending(_factory(db), scheduler=scheduler)
        if at < 4:
            chain = _started_chain(scheduler, flows[at + 1])
            assert len(chain) == at + 1
    assert [task_id for task_id, _kwargs in scheduler.calls] == [flow["id"] for flow in flows[1:5]]
    [(state, reason)] = await _states(db, flows[5]["id"])
    assert state == "refused" and reason == "loop protection: 5 flows in a row already led here, at most 5"
    assert (await db.execute(select(TriggerDelivery).where(TriggerDelivery.task_id == flows[4]["id"]))).scalar_one() \
        .state == "started"


@pytest.mark.asyncio
async def test_a_triage_follow_up_or_next_story_keeps_the_chain_of_the_run_it_continues(
    client, db, tickets, scheduler,  # noqa: F811
):
    author, headers, workspace_id = await _person(client, db, "member")
    flow = await _flow(client, db, headers, workspace_id, [{"type": "octryx.run.failed"}])
    for link in ({"routed_from": None}, {"epic_chain": None}):
        triaged = await _run(db, workspace_id, flow, author)
        key, = link
        follow_up = await _run(db, workspace_id, flow, author, key=f"follow-up-{key}")
        follow_up.context = {key: {"run_id": triaged.id} if key == "routed_from" else {"after_run": triaged.id}}
        await db.commit()
        await _end(db, follow_up, "failed")
    await dispatch_pending(_factory(db), scheduler=scheduler)
    assert scheduler.calls == []
    assert [state for state, _reason in await _states(db, flow["id"])] == ["refused", "refused"]


@pytest.mark.asyncio
async def test_a_run_that_fails_inside_another_flows_step_carries_both_causes(
    client, db, tickets, scheduler,  # noqa: F811
):
    from app.services.flows.trigger_outbox import running

    author, headers, workspace_id = await _person(client, db, "member")
    watcher = await _flow(client, db, headers, workspace_id, [{"type": "octryx.run.failed"}])
    other = await _flow(client, db, headers, workspace_id, [])
    stepping = await _run(db, workspace_id, watcher, author)
    failing = await _run(db, workspace_id, other, author)
    with running(stepping.id, db):
        await _end(db, failing, "failed")
    await dispatch_pending(_factory(db), scheduler=scheduler)
    assert scheduler.calls == []
    [(state, reason)] = await _states(db, watcher["id"])
    assert state == "refused" and reason.startswith("loop protection: this flow already ran")
