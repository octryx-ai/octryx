from __future__ import annotations

import uuid
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.models import DeviceJob, Project, Session, UsageEvent
from app.services.devices.run_trace import GATEWAY_JOB_KEY
from app.services.gateway_contract.agent import EXTERNAL_AGENT_TYPE
from app.services.run_capability.worker_profiles import worker_tool_context_state
from app.services.session.children.budget import child_budget_exhausted
from app.services.session.children.cancel import cancel_children
from app.services.session.children.slots import children_of
from app.services.session.children.spawn import start_children
from app.services.session.children.tasks import ChildTask, TaskError, parse_tasks
from app.services.session_contracts.child_limits import (
    CANCEL_TOOL,
    CHILD_TASK_KEY,
    READ_ONLY_MODE,
    STATE_CANCELLED,
    STATE_QUEUED,
    STATE_RUNNING,
)
from app.services.tool_approval.gate import enforce_tool_approval
from app.tools.context import ToolContext
from tests.devices.test_agent_runtime_pool import _runner
from tests.devices.test_runner_pool import _runners_on  # noqa: F401 - the server runners are on

TASKS = [ChildTask("Map the order API", "List every order endpoint."),
         ChildTask("Check the tests", "Run the order tests."),
         ChildTask("Read the docs", "Summarize docs/orders.md.")]


async def _parent(db, user, project, **children) -> Session:
    project.config = {**(project.config or {}), "children": {"max_parallel": 2, **children}}
    parent = Session(user_id=user.id, project_id=project.id, agent_type="diagnosis", origin="device_chat",
                     metadata_={})
    db.add(parent)
    await db.commit()
    return parent


def _task(child: Session) -> dict:
    return child.metadata_[CHILD_TASK_KEY]


async def _job(db, session_id: str) -> DeviceJob | None:
    return (await db.execute(select(DeviceJob).where(DeviceJob.session_id == session_id))).scalar_one_or_none()


@pytest.mark.asyncio
async def test_the_workspace_total_stops_a_runaway_fan_out(client, db, auth_user):
    _runner_device, project = await _runner(client, db)
    parent = await _parent(db, auth_user, project, max_total=3)
    await start_children(db, parent=parent, user_id=auth_user.id, tasks=TASKS[:2])

    answer = await start_children(db, parent=parent, user_id=auth_user.id, tasks=TASKS[1:])

    assert (answer["state"], answer["reason"]) == ("denied", "children_total_limit")
    assert "children.max_total" in answer["message"] and len(await children_of(db, parent.id)) == 2


@pytest.mark.asyncio
async def test_budgets_take_the_workspace_default_and_stop_at_its_maximum(client, db, auth_user):
    _runner_device, project = await _runner(client, db)
    parent = await _parent(db, auth_user, project, default_budget_usd=2, max_budget_usd="5")

    over = await start_children(db, parent=parent, user_id=auth_user.id,
                                tasks=[ChildTask("Big", "p", budget_usd=Decimal("6"))])
    answer = await start_children(db, parent=parent, user_id=auth_user.id,
                                  tasks=[TASKS[0], ChildTask("Own", "p", budget_usd=Decimal("4.5"))])

    assert (over["state"], over["reason"]) == ("needs_clarification", "budget_over_limit")
    assert answer["state"] == "started"
    assert [_task(child).get("budget_usd") for child in await children_of(db, parent.id)] == ["2", "4.5"]


@pytest.mark.asyncio
async def test_without_a_workspace_budget_a_child_has_none(client, db, auth_user):
    _runner_device, project = await _runner(client, db)
    parent = await _parent(db, auth_user, project)

    await start_children(db, parent=parent, user_id=auth_user.id, tasks=TASKS[:1])

    assert "budget_usd" not in _task((await children_of(db, parent.id))[0])


@pytest.mark.asyncio
async def test_an_invalid_budget_setting_starts_nothing(client, db, auth_user):
    _runner_device, project = await _runner(client, db)
    parent = await _parent(db, auth_user, project, max_budget_usd="lots")

    answer = await start_children(db, parent=parent, user_id=auth_user.id, tasks=TASKS[:1])

    assert (answer["state"], answer["reason"]) == ("needs_configuration", "children_config_invalid")


@pytest.mark.asyncio
async def test_a_read_only_child_runs_in_plan_mode(client, db, auth_user):
    _runner_device, project = await _runner(client, db)
    parent = await _parent(db, auth_user, project)

    await start_children(db, parent=parent, user_id=auth_user.id, tasks=[ChildTask("Look", "p", read_only=True)])
    await db.commit()

    (child,) = await children_of(db, parent.id)
    assert _task(child)["read_only"] is True
    assert (await _job(db, child.id)).turn_permission_mode == READ_ONLY_MODE


@pytest.mark.parametrize(("raw", "reason"), [
    ([{"title": "t", "prompt": "p", "budget_usd": 0}], "budget_invalid"),
    ([{"title": "t", "prompt": "p", "budget_usd": "much"}], "budget_invalid"),
    ([{"title": "t", "prompt": "p", "read_only": "yes"}], "read_only_invalid"),
])
def test_a_task_budget_and_read_only_flag_are_checked(raw, reason):
    with pytest.raises(TaskError) as refused:
        parse_tasks(raw)
    assert refused.value.reason == reason


@pytest.mark.asyncio
async def test_the_gateway_refuses_a_child_whose_budget_is_spent(client, db, auth_user):
    runner, project = await _runner(client, db)
    parent = await _parent(db, auth_user, project)
    await start_children(db, parent=parent, user_id=auth_user.id,
                         tasks=[ChildTask("Map", "p", budget_usd=Decimal("1.5"))])
    await db.commit()
    (child,) = await children_of(db, parent.id)
    job = await _job(db, child.id)
    gateway = Session(user_id=auth_user.id, project_id=project.id, agent_type=EXTERNAL_AGENT_TYPE,
                      origin="model_gateway", metadata_={GATEWAY_JOB_KEY: job.id})
    db.add(gateway)
    await db.flush()
    db.add(UsageEvent(id=str(uuid.uuid4()), session_id=gateway.id, user_id=auth_user.id, cost=Decimal("1.0")))
    await db.commit()

    assert await child_budget_exhausted(db, gateway.id) is None

    db.add(UsageEvent(id=str(uuid.uuid4()), session_id=gateway.id, user_id=auth_user.id, cost=Decimal("0.6")))
    await db.commit()

    assert "1.5 USD is used up" in await child_budget_exhausted(db, gateway.id)
    parent_gateway = Session(user_id=auth_user.id, project_id=project.id, agent_type=EXTERNAL_AGENT_TYPE,
                             origin="model_gateway", metadata_={})
    db.add(parent_gateway)
    await db.commit()
    assert await child_budget_exhausted(db, parent_gateway.id) is None


@pytest.mark.asyncio
async def test_cancel_drops_queued_children_and_stops_running_ones(client, db, auth_user):
    _runner_device, project = await _runner(client, db)
    parent = await _parent(db, auth_user, project)
    await start_children(db, parent=parent, user_id=auth_user.id, tasks=TASKS)
    await db.commit()
    first, second, third = await children_of(db, parent.id)
    assert [_task(child)["state"] for child in (first, second, third)] == [STATE_RUNNING, STATE_RUNNING,
                                                                          STATE_QUEUED]

    answer = await cancel_children(db, parent=parent, user_id=auth_user.id, session_ids=None)
    await db.commit()

    assert answer["cancelled"] == [third.id] and sorted(answer["stopping"]) == sorted([first.id, second.id])
    states = [_task(child)["state"] for child in await children_of(db, parent.id)]
    assert states == [STATE_CANCELLED] * 3  # undelivered turns end at once
    unknown = await cancel_children(db, parent=parent, user_id=auth_user.id, session_ids=["not-a-child"])
    assert (unknown["state"], unknown["reason"]) == ("needs_clarification", "child_session_unknown")


@pytest.mark.asyncio
async def test_cancelling_own_children_needs_no_approval(client, db, auth_user):
    _runner_device, project = await _runner(client, db)
    parent = await _parent(db, auth_user, project)
    project = await db.get(Project, project.id)
    context = ToolContext(user_id=auth_user.id, project_ids=[project.id], roles=["member"], session_id=parent.id,
                          project_config=project.config, db=db, run_capability=worker_tool_context_state("mcp_session"))

    assert await enforce_tool_approval(CANCEL_TOOL, {}, context) is None


@pytest.mark.asyncio
async def test_with_only_a_maximum_a_task_without_a_budget_gets_the_maximum(client, db, auth_user):
    _runner_device, project = await _runner(client, db)
    parent = await _parent(db, auth_user, project, max_budget_usd=5)

    await start_children(db, parent=parent, user_id=auth_user.id, tasks=TASKS[:1])

    assert _task((await children_of(db, parent.id))[0])["budget_usd"] == "5"


@pytest.mark.asyncio
async def test_a_read_only_child_resumes_in_plan_mode_after_its_approval(client, db, auth_user):
    from app.models import Approval
    from app.services.devices.agent_runtime import resume_device_thread
    from app.services.devices.job_events import apply_event

    _runner_device, project = await _runner(client, db)
    parent = await _parent(db, auth_user, project)
    await start_children(db, parent=parent, user_id=auth_user.id, tasks=[ChildTask("Look", "p", read_only=True)])
    await db.commit()
    (child,) = await children_of(db, parent.id)
    job = await _job(db, child.id)
    approval = Approval(session_id=child.id, requested_by=auth_user.id, action="Approve a read", status="pending")
    db.add(approval)
    await apply_event(db, job, "turn_finished", {"turn_id": job.turn_id, "status": "success",
                                                  "result_text": "Waiting."}, limits={})
    await db.commit()

    assert await resume_device_thread(db, session=child, approval=approval, decision="approved") is True
    await db.refresh(job)

    assert job.turn_count == 2 and job.turn_permission_mode == READ_ONLY_MODE


@pytest.mark.asyncio
async def test_cancelling_a_child_waiting_for_an_approval_ends_it_and_starts_the_next(client, db, auth_user):
    from app.models import Approval
    from app.services.devices.agent_runtime import resume_device_thread
    from app.services.devices.job_events import apply_event

    _runner_device, project = await _runner(client, db)
    parent = await _parent(db, auth_user, project, max_parallel=1)
    await start_children(db, parent=parent, user_id=auth_user.id, tasks=TASKS[:2])
    await db.commit()
    waiting, queued = await children_of(db, parent.id)
    approval = Approval(session_id=waiting.id, requested_by=auth_user.id, action="Approve a write", status="pending")
    db.add(approval)
    job = await _job(db, waiting.id)
    await apply_event(db, job, "turn_finished", {"turn_id": job.turn_id, "status": "success",
                                                  "result_text": "Waiting."}, limits={})
    await db.commit()

    await cancel_children(db, parent=parent, user_id=auth_user.id, session_ids=[waiting.id])
    await db.commit()

    await db.refresh(approval)
    assert approval.status == "expired"
    assert [_task(child)["state"] for child in await children_of(db, parent.id)] == [STATE_CANCELLED, STATE_RUNNING]
    assert await _job(db, queued.id) is not None
    assert await resume_device_thread(db, session=waiting, approval=approval, decision="approved") is False
