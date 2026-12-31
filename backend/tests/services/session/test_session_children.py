from __future__ import annotations

import pytest
from sqlalchemy import select

from app.models import Approval, DeviceJob, Project, Session
from app.services.devices.job_events import apply_event
from app.services.devices.jobs import request_stop
from app.services.session.children.prompts import REPORT_INSTRUCTION
from app.services.session.children.slots import children_of
from app.services.session.children.spawn import start_children
from app.services.session.children.tasks import ChildTask, TaskError, parse_tasks
from app.services.session_contracts.child_limits import (
    CHILD_TASK_KEY,
    STATE_FAILED,
    STATE_FINISHED,
    STATE_NEEDS_CONFIGURATION,
    STATE_QUEUED,
    STATE_RUNNING,
    TRIGGER_CHILD,
)
from tests.devices.test_agent_runtime_pool import _runner
from tests.devices.test_runner_pool import _runners_on  # noqa: F401 - the server runners are on

TASKS = [ChildTask("Map the order API", "List every order endpoint."),
         ChildTask("Check the tests", "Run the order tests and report failures."),
         ChildTask("Read the docs", "Summarize docs/orders.md.")]


async def _parent(db, user, project, *, depth: int = 0, max_parallel: int | None = 2) -> Session:
    if max_parallel is not None:
        project.config = {**(project.config or {}), "children": {"max_parallel": max_parallel}}
    parent = Session(user_id=user.id, project_id=project.id, agent_type="diagnosis", origin="device_chat",
                     metadata_={}, sub_agent_depth=depth)
    db.add(parent)
    await db.commit()
    return parent


def _states(children: list[Session]) -> list[str]:
    return [child.metadata_[CHILD_TASK_KEY]["state"] for child in children]


async def _job(db, session_id: str) -> DeviceJob | None:
    return (await db.execute(select(DeviceJob).where(DeviceJob.session_id == session_id))).scalar_one_or_none()


@pytest.mark.asyncio
async def test_children_start_on_the_pool_up_to_the_workspace_limit_and_queue_the_rest(client, db, auth_user):
    _runner_device, project = await _runner(client, db)
    parent = await _parent(db, auth_user, project)

    answer = await start_children(db, parent=parent, user_id=auth_user.id, tasks=TASKS)
    await db.commit()

    assert answer["state"] == "started" and answer["max_parallel"] == 2
    children = await children_of(db, parent.id)
    assert [child.metadata_["title"] for child in children] == [task.title for task in TASKS]
    assert _states(children) == [STATE_RUNNING, STATE_RUNNING, STATE_QUEUED]
    assert all(child.parent_session_id == parent.id and child.sub_agent_depth == 1 and child.origin == "sub_agent"
               and child.metadata_["trigger"] == TRIGGER_CHILD for child in children)
    first = await _job(db, children[0].id)
    assert first is not None and first.turn_prompt == TASKS[0].prompt + REPORT_INSTRUCTION
    assert await _job(db, children[2].id) is None


@pytest.mark.asyncio
async def test_a_finished_child_starts_the_next_queued_one(client, db, auth_user):
    _runner_device, project = await _runner(client, db)
    parent = await _parent(db, auth_user, project)
    await start_children(db, parent=parent, user_id=auth_user.id, tasks=TASKS)
    await db.commit()
    first, _second, third = await children_of(db, parent.id)
    job = await _job(db, first.id)

    await apply_event(db, job, "turn_finished", {"turn_id": job.turn_id, "status": "success",
                                                  "result_text": "Seven endpoints."}, limits={})
    await db.commit()

    assert _states(await children_of(db, parent.id)) == [STATE_FINISHED, STATE_RUNNING, STATE_RUNNING]
    assert await _job(db, third.id) is not None


@pytest.mark.asyncio
async def test_a_child_session_cannot_start_children(client, db, auth_user):
    _runner_device, project = await _runner(client, db)
    child = await _parent(db, auth_user, project, depth=1)

    answer = await start_children(db, parent=child, user_id=auth_user.id, tasks=TASKS[:1])

    assert (answer["state"], answer["reason"]) == ("denied", "child_depth_limit")
    assert await children_of(db, child.id) == []


@pytest.mark.asyncio
async def test_an_invalid_children_setting_starts_nothing(client, db, auth_user):
    _runner_device, project = await _runner(client, db)
    parent = await _parent(db, auth_user, project, max_parallel=0)

    answer = await start_children(db, parent=parent, user_id=auth_user.id, tasks=TASKS[:1])

    assert (answer["state"], answer["reason"]) == ("needs_configuration", "children_config_invalid")
    assert await children_of(db, parent.id) == []


@pytest.mark.asyncio
async def test_without_a_setting_three_children_run_at_once(client, db, auth_user):
    _runner_device, project = await _runner(client, db)
    parent = await _parent(db, auth_user, project, max_parallel=None)

    answer = await start_children(db, parent=parent, user_id=auth_user.id, tasks=[*TASKS, ChildTask("Four", "4")])

    assert answer["max_parallel"] == 3
    assert _states(await children_of(db, parent.id)) == [STATE_RUNNING] * 3 + [STATE_QUEUED]


@pytest.mark.parametrize(("raw", "reason"), [
    (None, "tasks_missing"),
    ([], "tasks_missing"),
    ([{"title": "No prompt"}], "task_incomplete"),
    ([{"title": "x" * 121, "prompt": "p"}], "task_too_long"),
    ([{"title": "t", "prompt": "p"}] * 9, "too_many_tasks"),
])
def test_tasks_are_checked_before_anything_starts(raw, reason):
    with pytest.raises(TaskError) as refused:
        parse_tasks(raw)
    assert refused.value.reason == reason


@pytest.mark.asyncio
async def test_a_stopped_child_that_never_ran_gives_its_place_to_the_next_one(client, db, auth_user):
    _runner_device, project = await _runner(client, db)
    parent = await _parent(db, auth_user, project)
    await start_children(db, parent=parent, user_id=auth_user.id, tasks=TASKS)
    await db.commit()
    first, _second, third = await children_of(db, parent.id)

    await request_stop(db, await _job(db, first.id), actor_id=auth_user.id)
    await db.commit()

    assert _states(await children_of(db, parent.id)) == [STATE_FAILED, STATE_RUNNING, STATE_RUNNING]
    assert await _job(db, third.id) is not None


@pytest.mark.asyncio
async def test_a_turn_that_waits_for_an_approval_keeps_its_place(client, db, auth_user):
    _runner_device, project = await _runner(client, db)
    parent = await _parent(db, auth_user, project)
    await start_children(db, parent=parent, user_id=auth_user.id, tasks=TASKS)
    await db.commit()
    first, _second, third = await children_of(db, parent.id)
    db.add(Approval(session_id=first.id, requested_by=auth_user.id, action="Approve tool execution for a write",
                    status="pending"))
    job = await _job(db, first.id)

    await apply_event(db, job, "turn_finished", {"turn_id": job.turn_id, "status": "success",
                                                  "result_text": "Waiting for the approval."}, limits={})
    await db.commit()

    assert _states(await children_of(db, parent.id)) == [STATE_RUNNING, STATE_RUNNING, STATE_QUEUED]
    assert await _job(db, third.id) is None


@pytest.mark.asyncio
async def test_queued_children_report_a_limit_that_became_invalid(client, db, auth_user):
    _runner_device, project = await _runner(client, db)
    parent = await _parent(db, auth_user, project)
    await start_children(db, parent=parent, user_id=auth_user.id, tasks=TASKS)
    await db.commit()
    first = (await children_of(db, parent.id))[0]
    project = await db.get(Project, project.id)
    project.config = {**(project.config or {}), "children": {"max_parallel": 99}}
    job = await _job(db, first.id)

    await apply_event(db, job, "turn_finished", {"turn_id": job.turn_id, "status": "success",
                                                  "result_text": "Done."}, limits={})
    await db.commit()

    assert _states(await children_of(db, parent.id))[2] == STATE_NEEDS_CONFIGURATION


@pytest.mark.asyncio
async def test_a_call_whose_children_all_were_refused_keeps_nothing_and_says_why(db, auth_user):
    project = (await db.execute(select(Project).where(Project.name == "acme-orders"))).scalar_one()
    parent = await _parent(db, auth_user, project)

    answer = await start_children(db, parent=parent, user_id=auth_user.id, tasks=TASKS[:2])
    await db.commit()

    assert answer["state"] != "started" and answer["reason"], answer
    assert await children_of(db, parent.id) == []


@pytest.mark.asyncio
async def test_a_dispatch_that_ends_a_sibling_on_the_way_starts_no_child_twice(client, db, auth_user, monkeypatch):
    from app.services.devices import chat_turn
    from app.services.devices.job_state import STATUS_IDLE
    from app.services.session.children.ended import child_turn_ended

    _runner_device, project = await _runner(client, db)
    parent = await _parent(db, auth_user, project)
    await start_children(db, parent=parent, user_id=auth_user.id, tasks=TASKS)
    await db.commit()
    first, second, third = await children_of(db, parent.id)
    real_start = chat_turn.start_device_turn

    async def start_with_a_sweep(db, **kwargs):
        swept = await _job(db, second.id)
        if swept.status != STATUS_IDLE:  # like the dispatch gate's lost-job sweep, before this dispatch
            swept.status = STATUS_IDLE
            await child_turn_ended(db, second.id, failed=True)
        return await real_start(db, **kwargs)

    monkeypatch.setattr(chat_turn, "start_device_turn", start_with_a_sweep)
    (await _job(db, first.id)).status = STATUS_IDLE
    await child_turn_ended(db, first.id, failed=False)
    await db.commit()

    jobs = (await db.execute(select(DeviceJob).where(DeviceJob.session_id == third.id))).scalars().all()
    assert len(jobs) == 1
    assert _states(await children_of(db, parent.id)) == [STATE_FINISHED, STATE_FAILED, STATE_RUNNING]
