"""What generating an Action from a chat refuses, and what an unexpected failure tells the caller and the log."""

from __future__ import annotations

import json
import logging
import uuid
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy import func, insert, select
from sqlalchemy.exc import IntegrityError

from app.models import Message, Project, Session, Task, TaskStep, User
from app.web.chat import task_generation

SECRET = "customer-secret-parameter"
ROUTE_LOGGER = "app.web.routers.chat_sessions_actions"


async def _chat(db, user: User, *, with_workspace: bool = True) -> Session:
    # The Workspace exists either way: it must never be picked for a chat that has none.
    project = Project(id=str(uuid.uuid4()), name=f"ws-{uuid.uuid4().hex[:6]}", is_active=True)
    session = Session(id=str(uuid.uuid4()), user_id=user.id, project_id=project.id if with_workspace else None,
                      agent_type="diagnosis", status="active", metadata_={})
    db.add_all([project, session])
    await db.flush()
    db.add(Message(id=str(uuid.uuid4()), session_id=session.id, role="user", content="check the build nightly"))
    await db.flush()
    return session


async def _stored(db) -> tuple[int, int]:
    return (await db.scalar(select(func.count()).select_from(Task)),
            await db.scalar(select(func.count()).select_from(TaskStep)))


@pytest.fixture
def model(monkeypatch):
    # The model boundary: ``answer`` is its content, ``failure`` an async callable run before it answers.
    fake = SimpleNamespace(answer="", failure=None, calls=0)

    async def candidates(_db, _session):
        return [(SimpleNamespace(id="p", name="direct"), "model-1")], None, None

    async def dispatch(db, **_call):
        fake.calls += 1
        if fake.failure is not None:
            await fake.failure(db)
        return {"content": fake.answer}

    monkeypatch.setattr(task_generation, "_task_extraction_candidates", candidates)
    monkeypatch.setattr(task_generation, "_dispatch_task_extraction", dispatch)
    return fake


async def _generate(client, session: Session):
    return await client.post(f"/chat/api/sessions/{session.id}/generate-task")


@pytest.mark.parametrize("steps", [["a"], [{"name": "ok"}, None], [["nested"]], {"name": "x"}, "a", "", {}, 0, False, 3])
async def test_steps_of_the_wrong_shape_are_refused_and_nothing_is_stored(admin_client, db, auth_user, model, steps):
    session = await _chat(db, auth_user)
    before = await _stored(db)
    model.answer = json.dumps({"name": "x", "steps": steps})
    response = await _generate(admin_client, session)
    assert (response.status_code, response.json()["detail"]) == (422, "AI could not generate a valid task structure")
    assert await _stored(db) == before


@pytest.mark.parametrize("answer", [{"name": "x"}, {"name": "x", "steps": None}, {"name": "x", "steps": []}])
async def test_an_action_without_steps_is_still_stored(admin_client, db, auth_user, model, answer):
    session = await _chat(db, auth_user)
    model.answer = json.dumps(answer)
    response = await _generate(admin_client, session)
    assert response.status_code == 200, response.text
    assert (await db.get(Task, response.json()["task_id"])).project_id == session.project_id


@pytest.mark.parametrize("answer", [
    {"name": "n" * 201},
    {"name": "x", "agent_type": "a" * 51},
    {"name": "x", "steps": [{"name": "ok"}, {"name": "n" * 201}]},
    {"name": "x", "steps": [{"name": "ok"}, {"name": "late", "step_type": "t" * 51}]},
    {"name": "x", "steps": [{"name": ["n" * 200]}]},
], ids=["task-name", "agent-type", "step-name", "step-type", "step-name-as-text"])
async def test_values_longer_than_their_column_are_refused_and_nothing_is_stored(
        admin_client, db, auth_user, model, answer):
    session = await _chat(db, auth_user)
    before = await _stored(db)
    model.answer = json.dumps(answer)
    response = await _generate(admin_client, session)
    assert (response.status_code, response.json()["detail"]) == (422, "AI generated a task with a value that is too long")
    assert await _stored(db) == before


async def test_values_that_exactly_fill_their_column_and_long_texts_are_stored_whole(
        admin_client, db, auth_user, model):
    session = await _chat(db, auth_user)
    step = {"name": "ü" * 200, "step_type": "t" * 50, "instructions": "i" * 5000}
    answer = {"name": "ä" * 200, "agent_type": "a" * 50, "description": "d" * 5000}
    model.answer = json.dumps({**answer, "steps": [step, {"name": None, "step_type": None}]})
    response = await _generate(admin_client, session)
    assert response.status_code == 200, response.text
    task = await db.get(Task, response.json()["task_id"])
    assert {key: getattr(task, key) for key in answer} == answer
    stored = (await db.scalars(select(TaskStep).where(TaskStep.task_id == task.id).order_by(TaskStep.position))).all()
    assert [(row.name, row.step_type, row.instructions) for row in stored] == [
        tuple(step.values()), ("Step 2", "analysis", "")]


async def test_a_chat_without_a_workspace_is_refused_before_the_model_is_called(admin_client, db, auth_user, model):
    session = await _chat(db, auth_user, with_workspace=False)
    before = await _stored(db)
    model.answer = json.dumps({"name": "x", "steps": []})
    response = await _generate(admin_client, session)
    assert response.status_code == 409, response.text
    detail = response.json()["detail"]
    assert (detail["state"], detail["code"]) == ("needs_configuration", "workspace_required")
    assert model.calls == 0
    assert await _stored(db) == before


async def test_storing_an_action_never_picks_a_workspace_itself(db, auth_user):
    from app.web.chat._generated_task import _persist_generated_task

    session = await _chat(db, auth_user, with_workspace=False)
    before = await _stored(db)
    with pytest.raises(HTTPException) as refused:
        await _persist_generated_task(db, session=session, user=auth_user, task_data={"name": "x"})
    assert (refused.value.status_code, refused.value.detail["code"]) == (409, "workspace_required")
    assert await _stored(db) == before


async def test_a_foreign_chat_without_a_workspace_stays_not_found(admin_client, db, model):
    other = User(username=f"web-{uuid.uuid4().hex[:8]}", email=f"{uuid.uuid4().hex[:8]}@example.invalid",
                 password_hash="x", is_active=True)
    db.add(other)
    await db.flush()
    response = await _generate(admin_client, await _chat(db, other, with_workspace=False))
    assert (response.status_code, response.json()["detail"]) == (404, "Session not found")
    assert model.calls == 0


async def test_a_database_failure_leaks_neither_sql_nor_parameters(admin_client, db, auth_user, model, caplog):
    session = await _chat(db, auth_user)
    taken = await db.scalar(select(Message.id).where(Message.session_id == session.id))
    raised: list[str] = []

    async def failure(open_db):
        try:
            await open_db.execute(insert(Message).values(id=taken, session_id=session.id, role="user", content=SECRET))
        except IntegrityError as exc:
            raised.append(str(exc))
            raise

    model.failure = failure
    with caplog.at_level(logging.DEBUG, logger=ROUTE_LOGGER):
        response = await _generate(admin_client, session)
    assert (response.status_code, response.json()["detail"]) == (
        500, "chat_task_generation_failed error_type=IntegrityError")
    # The database error itself carries both, so their absence below means something.
    [message] = raised
    assert SECRET in message and "INSERT INTO messages" in message

    [record] = [record for record in caplog.records if record.name == ROUTE_LOGGER]
    logged = logging.Formatter().format(record)
    assert "chat_task_generation_failed error_type=IntegrityError" in logged
    # The log still locates the failure.
    assert "chat_sessions_actions.py" in logged
    # No other logger may carry the statement or its parameters either.
    everything = "\n".join(logging.Formatter().format(record) for record in caplog.records)
    for surface in (response.text, everything):
        assert SECRET not in surface
        assert "INSERT INTO messages" not in surface
    assert "Traceback" not in response.text


async def test_a_refusal_raised_while_generating_keeps_its_status_and_detail(admin_client, db, auth_user, model):
    denial = {"status": "denied", "runtime_failure": False}

    async def failure(_db):
        raise HTTPException(status_code=409, detail=denial)

    session = await _chat(db, auth_user)
    model.failure = failure
    response = await _generate(admin_client, session)
    assert (response.status_code, response.json()["detail"]) == (409, denial)
