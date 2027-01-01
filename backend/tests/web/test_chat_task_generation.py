"""A chat becomes a stored, paused Action of its own Workspace, and only for the person the chat belongs to."""

from __future__ import annotations

import json
import uuid
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app.models import Message, Project, Session, Task, TaskStep, User
from app.services.model_dispatch.owners import dispatch_owner

ANSWER = json.dumps({"name": "Nightly check", "description": "Look at the build",
                     "steps": [{"name": "Read", "instructions": "Read the log"}, {"name": "Report"}]})


async def _chat(db, user: User) -> Session:
    project = Project(id=str(uuid.uuid4()), name=f"ws-{uuid.uuid4().hex[:6]}", is_active=True)
    session = Session(id=str(uuid.uuid4()), user_id=user.id, project_id=project.id, agent_type="diagnosis",
                      status="active", metadata_={})
    db.add_all([project, session])
    await db.flush()
    db.add(Message(id=str(uuid.uuid4()), session_id=session.id, role="user", content="check the build nightly"))
    await db.flush()
    return session


@pytest.fixture
def answered(monkeypatch):
    from app.web.chat import task_generation

    seen: list[dict] = []

    async def candidates(_db, _session):
        return [(SimpleNamespace(id="p", name="direct"), "model-1")], None, None

    async def dispatch(_db, **call):
        seen.append(call)
        return {"content": f"```json\n{ANSWER}\n```"}

    monkeypatch.setattr(task_generation, "_task_extraction_candidates", candidates)
    monkeypatch.setattr(task_generation, "_dispatch_task_extraction", dispatch)
    return seen


async def test_the_route_stores_the_generated_action_in_the_chats_workspace(admin_client, db, auth_user, answered):
    session = await _chat(db, auth_user)
    response = await admin_client.post(f"/chat/api/sessions/{session.id}/generate-task")
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload == {"task_id": payload["task_id"], "task_name": "Nightly check",
                       "task_url": f"/admin/tasks?task_id={payload['task_id']}"}

    task = await db.get(Task, payload["task_id"])
    assert (task.project_id, task.owner_id, task.is_active) == (session.project_id, auth_user.id, False)
    steps = (await db.execute(select(TaskStep).where(TaskStep.task_id == task.id).order_by(TaskStep.position))).scalars()
    assert [step.name for step in steps] == ["Read", "Report"]
    [call] = answered
    assert call["session"].id == session.id
    assert "USER: check the build nightly" in call["llm_messages"][1]["content"]


async def test_a_foreign_chat_is_not_found_and_never_dispatched(admin_client, db, answered):
    other = User(username=f"web-{uuid.uuid4().hex[:8]}", email=f"{uuid.uuid4().hex[:8]}@example.invalid",
                 password_hash="x", is_active=True)
    db.add(other)
    await db.flush()
    session = await _chat(db, other)
    response = await admin_client.post(f"/chat/api/sessions/{session.id}/generate-task")
    assert (response.status_code, response.json()["detail"]) == (404, "Session not found")
    assert answered == []


async def test_without_a_login_nothing_is_dispatched(client, db, auth_user, answered):
    session = await _chat(db, auth_user)
    response = await client.post(f"/chat/api/sessions/{session.id}/generate-task")
    assert response.status_code == 401
    assert answered == []


def test_the_dispatch_inventory_names_the_module_that_dispatches():
    from app.web.chat import task_generation

    module = dispatch_owner("chat_turn_task_extraction").module
    assert module == f"{task_generation.__name__.replace('.', '/')}.py"
