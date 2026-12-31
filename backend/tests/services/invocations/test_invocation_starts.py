from __future__ import annotations

import uuid

import pytest
from sqlalchemy import select

from app.models import Task, User
from tests.knowledge_evidence_seed_support import seed_workspace
from tests.services.invocations.invocation_support import integration_key

pytestmark = pytest.mark.asyncio


async def _admin_id(db) -> str:
    return (await db.execute(select(User.id).where(User.username == "admin"))).scalar_one()


async def _invoke(client, key, workspace_id: str, kind: str, target: str, value: dict) -> dict:
    response = await client.post(f"/api/v1/workspaces/{workspace_id}/invocations",
                                 json={"target": {"kind": kind, "key": target}, "input": value}, headers=key)
    assert response.status_code == 202, response.text
    return response.json()


async def test_an_unknown_target_needs_configuration(client, auth_headers, db):
    workspace_id = await seed_workspace(db)
    await db.commit()
    _integration, key = await integration_key(client, auth_headers, workspace_id, ["write"])
    for kind, code in (("workflow", "unknown_workflow"), ("action", "unknown_action"), ("agent", "unknown_agent")):
        answer = await _invoke(client, key, workspace_id, kind, "no-such-target", {"prompt": "x"})
        assert (answer["status"], answer["reason"]["code"]) == ("needs_configuration", code), kind


async def test_an_agent_invocation_needs_a_prompt(client, auth_headers, db):
    workspace_id = await seed_workspace(db)
    await db.commit()
    _integration, key = await integration_key(client, auth_headers, workspace_id, ["sessions:write"])
    answer = await _invoke(client, key, workspace_id, "agent", "any", {"text": "no prompt"})
    assert (answer["status"], answer["reason"]["code"]) == ("denied", "input_missing")


def _action(workspace_id: str, owner_id: str, name: str = "Triage") -> Task:
    return Task(id=str(uuid.uuid4()), project_id=workspace_id, name=name, task_type="agent_run", config={},
                dispatch_binding="task_definition", owner_id=owner_id)


def _scheduler(monkeypatch) -> list[dict]:
    queued: list[dict] = []

    class Scheduler:
        async def run_task_now(self, task_id, **kwargs):
            queued.append({"task_id": task_id, **kwargs})
            return {"status": "queued", "task_run_id": "run-0001"}

        async def claim_queued_run(self, _task_run_id):
            return False

    import app.runtime_lifecycle as lifecycle

    monkeypatch.setattr(lifecycle, "get_task_scheduler", lambda: Scheduler())
    return queued


async def _grant(client, auth_headers, workspace_id: str, integration: dict, task_id: str, *, granted=True) -> None:
    path = f"/api/v1/workspaces/{workspace_id}/integrations/{integration['id']}/actions/{task_id}"
    response = await (client.put(path, headers=auth_headers) if granted else client.delete(path, headers=auth_headers))
    assert response.status_code == 200, response.text


async def test_an_integration_invokes_an_action_only_with_a_grant_on_it(client, auth_headers, db, monkeypatch):
    workspace_id = await seed_workspace(db)
    task = _action(workspace_id, await _admin_id(db), name="Triage")
    db.add(task)
    await db.commit()
    integration, key = await integration_key(client, auth_headers, workspace_id, ["tasks:trigger"])
    queued = _scheduler(monkeypatch)
    ungranted = await _invoke(client, key, workspace_id, "action", task.id, {"ticket": "SHOP-101"})
    assert (ungranted["status"], ungranted["reason"]["code"], queued) == ("needs_configuration", "unknown_action", [])
    await _grant(client, auth_headers, workspace_id, integration, task.id)
    answer = await _invoke(client, key, workspace_id, "action", task.id, {"ticket": "SHOP-101"})
    assert answer["status"] == "queued"
    [call] = queued
    # Started by the principal: its turn runs as the principal, so its cost counts toward the integration's cap.
    assert (call["task_id"], call["trigger_type"], call["started_by"]) == (
        task.id, "invocation", integration["principal_user_id"])
    assert call["run_input"] == {"invocation_input": {"ticket": "SHOP-101"}}
    listed = (await client.get(f"/api/v1/workspaces/{workspace_id}/integrations", headers=auth_headers)).json()
    assert listed["items"][0]["action_grants"] == [task.id]
    await _grant(client, auth_headers, workspace_id, integration, task.id, granted=False)
    revoked = await _invoke(client, key, workspace_id, "action", task.id, {})
    assert revoked["reason"]["code"] == "unknown_action" and len(queued) == 1


async def test_another_members_action_answers_like_an_unknown_one_and_never_runs(
        client, auth_headers, db, monkeypatch):
    from tests.knowledge_evidence_seed_support import seed_member
    from tests.services.auth.api_key_support import key_headers

    workspace_id = await seed_workspace(db)
    owner = await seed_member(db, workspace_id=workspace_id, role="member", username="action-owner-a")
    other = await seed_member(db, workspace_id=workspace_id, role="member", username="action-caller-b")
    task = _action(workspace_id, owner, name="A's own")
    db.add(task)
    await db.commit()
    queued = _scheduler(monkeypatch)
    answer = await _invoke(client, await key_headers(db, other, ["tasks:trigger"]), workspace_id, "action", task.id,
                           {})
    assert (answer["status"], answer["reason"]["code"], queued) == ("needs_configuration", "unknown_action", [])
    mine = await _invoke(client, await key_headers(db, owner, ["tasks:trigger"]), workspace_id, "action", task.id, {})
    assert mine["status"] == "queued" and queued[0]["started_by"] == owner


async def test_an_action_of_another_workspace_is_unknown(client, auth_headers, db):
    workspace_id, other = await seed_workspace(db), await seed_workspace(db)
    task = _action(other, await _admin_id(db), name="Elsewhere")
    db.add(task)
    await db.commit()
    _integration, key = await integration_key(client, auth_headers, workspace_id, ["tasks:trigger"])
    answer = await _invoke(client, key, workspace_id, "action", task.id, {})
    assert (answer["status"], answer["reason"]["code"]) == ("needs_configuration", "unknown_action")


async def _agent_start(client, auth_headers, db, monkeypatch, *, job_id: str | None, gate_status: str) -> dict:
    from app.models import Session
    from app.services.session import turn_start
    from app.services.session_contracts.turn_request import PreparedTurn
    from app.services.workspace_integrations.invocations import starts

    workspace_id = await seed_workspace(db)
    await db.commit()
    integration, key = await integration_key(client, auth_headers, workspace_id, ["sessions:write"])
    session = Session(id=str(uuid.uuid4()), user_id=integration["principal_user_id"], project_id=workspace_id,
                      origin="chat", metadata_={"execution_profile": {"status": gate_status, "reason": "Held."}})
    db.add(session)
    await db.commit()

    async def visible(_db, _user, _invocation):
        return object()

    async def start(_request, **_kwargs):
        return PreparedTurn(session_id=session.id, user_message_id="m1", prompt="Deploy", project_id=workspace_id,
                            agent_type="claude", runtime_target_id=None, thinking_level="default",
                            agent_definition=None, device_job_id=job_id)

    monkeypatch.setattr(starts, "_visible_agent", visible)
    monkeypatch.setattr(turn_start, "start_turn", start)
    answer = await _invoke(client, key, workspace_id, "agent", "agent-0001", {"prompt": "Deploy"})
    return answer | {"session": session.id}


@pytest.mark.parametrize(("gate_status", "expected"), [
    ("needs_approval", "needs_approval"), ("needs_configuration", "needs_configuration"),
    ("needs_clarification", "needs_clarification"), ("needs_confirmation", "needs_approval"), ("denied", "denied"),
])
async def test_a_turn_the_execution_gate_held_reads_as_the_gates_decision(
        client, auth_headers, db, monkeypatch, gate_status, expected):
    answer = await _agent_start(client, auth_headers, db, monkeypatch, job_id=None, gate_status=gate_status)
    assert (answer["status"], answer["reason"]["code"]) == (expected, f"turn_{gate_status}")


async def test_a_started_turn_links_exactly_the_runner_turn_it_handed_off(client, auth_headers, db, monkeypatch):
    from app.models.integration import Invocation

    answer = await _agent_start(client, auth_headers, db, monkeypatch, job_id="job-0001", gate_status="allowed")
    assert answer["status"] == "queued"
    invocation = await db.get(Invocation, answer["id"])
    assert (invocation.device_job_id, invocation.session_id) == ("job-0001", answer["session"])


async def test_an_action_that_runs_its_own_steps_refuses_input_instead_of_dropping_it(
        client, auth_headers, db, monkeypatch):
    from app.models.project.task import TaskStep

    workspace_id = await seed_workspace(db)
    await db.commit()
    integration, key = await integration_key(client, auth_headers, workspace_id, ["tasks:trigger"])
    task = _action(workspace_id, integration["principal_user_id"], name="Stepped")
    db.add(task)
    await db.flush()
    db.add(TaskStep(task_id=task.id, name="Check", step_type="analysis", position=1, is_enabled=True))
    await db.commit()
    queued = _scheduler(monkeypatch)
    answer = await _invoke(client, key, workspace_id, "action", task.id, {"ticket": "SHOP-102"})
    assert (answer["status"], answer["reason"]["code"]) == ("needs_configuration", "action_takes_no_input")
    assert queued == []
    assert (await _invoke(client, key, workspace_id, "action", task.id, {}))["status"] == "queued"
