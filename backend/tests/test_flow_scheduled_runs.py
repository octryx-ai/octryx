from __future__ import annotations

import pytest
from sqlalchemy import delete, select, update

from app.models import Task, TaskRun, UsageEvent, UserProject, WorkflowRun
from app.runtime_lifecycle import get_task_scheduler
from tests.flow_support import gateway_model, tickets  # noqa: F401 - fixtures
from tests.test_flows_api import FLOWS, _body, _person


async def _scheduled(db, task_id: str) -> TaskRun:
    await get_task_scheduler()._execute_task(task_id, trigger_type="schedule")
    return (await db.execute(select(TaskRun).where(TaskRun.task_id == task_id).order_by(
        TaskRun.started_at.desc()).limit(1))).scalar_one()


async def _flow(client, db, **extra) -> tuple[object, dict, str, dict]:
    author, headers, workspace_id = await _person(client, db, "member")
    created = await client.post(FLOWS, json=_body(workspace_id, **extra), headers=headers)
    assert created.status_code == 201, created.text
    return author, headers, workspace_id, created.json()["flow"]


@pytest.mark.asyncio
async def test_a_flow_without_approval_finishes_in_one_scheduled_pass_and_counts_as_done(
    client, db, tickets, gateway_model,  # noqa: F811
):
    author, _headers, _workspace, flow = await _flow(
        client, db, params={**_body("x")["params"], "approval": False})
    task_run = await _scheduled(db, flow["id"])
    assert task_run.status == "success", task_run.output
    run = await db.get(WorkflowRun, task_run.output["workflow_run_id"])
    assert run.requested_by == author.id  # a scheduled run reads its sources as the flow's author
    assert (run.status, run.outcome) == ("completed", "done") and task_run.output["outcome"] == "done"


@pytest.mark.asyncio
async def test_a_budget_stop_in_a_scheduled_pass_is_the_runs_own_stop_not_a_missing_run(
    client, db, tickets, gateway_model,  # noqa: F811
):
    _author, headers, workspace_id, flow = await _flow(client, db)
    _admin, admin_headers, _ = await _person(client, db, "admin")
    await client.patch(f"{FLOWS}/{flow['id']}", json={"budget": {"max_cost_per_month_usd": 0.1}}, headers=admin_headers)
    first = (await client.post(f"{FLOWS}/{flow['id']}/run", headers=headers)).json()["run_id"]
    await db.execute(update(UsageEvent).where(UsageEvent.request_id.like(f"%:{first}:%")).values(cost=0.2))
    task_run = await _scheduled(db, flow["id"])
    assert (task_run.status, task_run.error) == ("error", "action_workflow_run_stopped")


@pytest.mark.parametrize("change", ["removed", "viewer", "admins_only"])
@pytest.mark.asyncio
async def test_a_flow_whose_author_left_or_lost_the_role_pauses_with_the_reason(
    client, db, tickets, gateway_model, change,  # noqa: F811
):
    author, headers, workspace_id, flow = await _flow(client, db)
    if change == "removed":
        await db.execute(delete(UserProject).where(UserProject.user_id == author.id))
    elif change == "viewer":
        await db.execute(update(UserProject).where(UserProject.user_id == author.id).values(role="viewer"))
    else:
        _admin, admin_headers, _ = await _person(client, db, "admin")
        await client.put(f"{FLOWS}/settings", params={"workspace_id": workspace_id}, json={"authors": "admins"},
                         headers=admin_headers)
    reason = "author_left" if change == "removed" else "author_role_lost"
    task_run = await _scheduled(db, flow["id"])
    assert (task_run.status, task_run.error) == ("error", reason)
    task = await db.get(Task, flow["id"])
    await db.refresh(task)
    assert task.is_active is False and task.config["flow"]["paused_reason"] == reason
    assert not (await db.execute(select(WorkflowRun).where(WorkflowRun.workflow_key == flow["workflow_key"]))).first()
