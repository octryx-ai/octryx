"""A device thread remembers whether its model was asked for or filled in, also when both are the same model."""

from __future__ import annotations

import pytest
from sqlalchemy import select

from app.models import DeviceJob, Session
from app.services.devices.agent_runtime import POOL_TARGET, resume_device_thread
from app.services.devices.chat_turn import start_device_turn
from app.services.devices.model_origin import DEFAULT, EXPLICIT, model_origin
from app.services.devices.runner_queue import claim_waiting
from tests.devices.device_support import RecordingConnection
from tests.devices.test_device_model_substitution import _device_runs_on, _sender  # noqa: F401 - autouse fixture
from tests.devices.test_runner_pool import _runners_on  # noqa: F401 - fixture
from tests.devices.test_runner_queue import _busy_runner
from tests.workflow_run_octryx_support import set_tool_defaults


async def _target(db, session_id: str) -> dict:
    session = await db.get(Session, session_id)
    await db.refresh(session)
    return session.metadata_["execution_target"]


async def _send(client, headers, project, model: str, **extra):
    response = await client.post("/chat/api/send", headers=headers, json={
        "prompt": "Fix the add function", "project_id": project.id,
        "execution_target": {**POOL_TARGET, "model": model}, **extra})
    assert response.status_code == 200, response.text


async def _job(db, user) -> DeviceJob:
    return (await db.execute(select(DeviceJob).where(DeviceJob.owner_user_id == user.id))).scalar_one()


async def _default_model(client, db, headers, user) -> tuple:
    runner, project, holder = await _busy_runner(client, db)
    holder.status = "idle"
    await db.flush()
    await _send(client, headers, project, "")
    job = await _job(db, user)
    return runner, project, job


@pytest.mark.asyncio
async def test_a_runners_own_model_is_recorded_as_a_default(client, db, auth_headers, auth_user):
    _runner, _project, job = await _default_model(client, db, auth_headers, auth_user)
    target = await _target(db, job.session_id)
    assert (target["model"], model_origin(target)) == (job.turn_model, DEFAULT)
    assert job.turn_model


@pytest.mark.asyncio
@pytest.mark.parametrize("asked, origin", [("co-sonnet", EXPLICIT), ("co-opus", EXPLICIT), ("", DEFAULT)])
async def test_a_queued_turn_keeps_the_origin_until_its_claim(client, db, auth_headers, auth_user, asked, origin):
    runner, project, holder = await _busy_runner(client, db)
    await _send(client, auth_headers, project, asked)
    job = await _job(db, auth_user)
    assert job.status == "waiting_runner"
    assert model_origin(await _target(db, job.session_id)) == (EXPLICIT if asked else "")
    holder.status = "idle"
    await db.flush()
    [claimed] = await claim_waiting(db, runner)
    target = (await db.get(Session, claimed.session_id)).metadata_["execution_target"]
    assert (target["model"], model_origin(target)) == (claimed.turn_model, origin)
    assert claimed.turn_model == asked or not asked


@pytest.mark.asyncio
async def test_a_replaced_model_keeps_the_origin_of_the_request(client, db, auth_headers, auth_user):
    session, send = await _sender(client, db, auth_headers, auth_user)
    await set_tool_defaults(db, session.project_id, device_models="nearest")
    await db.commit()
    assert (await send("co-opus-9")).status_code == 200
    target = await _target(db, session.id)
    assert (target["model"], target["model_requested"], model_origin(target)) == ("co-opus", "co-opus-9", EXPLICIT)


@pytest.mark.asyncio
@pytest.mark.parametrize("asked", ["", "co-sonnet"])
async def test_a_platform_follow_up_turn_keeps_the_threads_origin(client, db, auth_headers, auth_user, asked):
    import types

    runner, project, holder = await _busy_runner(client, db)
    holder.status = "idle"
    await db.flush()
    await _send(client, auth_headers, project, asked)
    job = await _job(db, auth_user)
    before = await _target(db, job.session_id)
    job.status, job.turn_state = "idle", "done"
    await db.flush()
    approval = types.SimpleNamespace(id="a1", action="write", reason="")
    assert await resume_device_thread(db, session=await db.get(Session, job.session_id), approval=approval,
                                      decision="approved")
    after = await _target(db, job.session_id)
    assert (after["model"], model_origin(after)) == (before["model"], EXPLICIT if asked else DEFAULT)


@pytest.mark.asyncio
@pytest.mark.parametrize("labelled", [True, False], ids=["default", "historical"])
async def test_a_client_repeating_the_recorded_model_chooses_nothing_new(client, db, auth_headers, auth_user,
                                                                         labelled):
    _runner, project, job = await _default_model(client, db, auth_headers, auth_user)
    session = await db.get(Session, job.session_id)
    recorded = dict(session.metadata_["execution_target"])
    if not labelled:
        recorded.pop("model_origin")
        session.metadata_ = {**session.metadata_, "execution_target": recorded}
    job.status, job.turn_state = "idle", "done"
    await db.flush()
    await _send(client, auth_headers, project, recorded["model"], session_id=session.id)
    assert model_origin(await _target(db, session.id)) == (DEFAULT if labelled else "")
    job.status, job.turn_state = "idle", "done"
    await db.flush()
    other = "co-opus" if recorded["model"] == "co-sonnet" else "co-sonnet"
    await _send(client, auth_headers, project, other, session_id=session.id)
    assert model_origin(await _target(db, session.id)) == EXPLICIT


@pytest.mark.asyncio
async def test_an_unlabelled_caller_stays_unlabelled(client, db, auth_headers, auth_user):
    session, _send_model = await _sender(client, db, auth_headers, auth_user)
    [device_id] = [key for key, value in _connections().items() if isinstance(value, RecordingConnection)]
    await start_device_turn(db, user_id=auth_user.id, prompt="Go on", session_id=session.id, target={
        "kind": "device", "device_id": device_id, "folder": "/home/sample/src", "profile": "governed",
        "model": "co-opus"})
    target = await _target(db, session.id)
    assert (target["model"], model_origin(target)) == ("co-opus", "")


def _connections() -> dict:
    from app.services.devices.hub import device_hub

    return device_hub._connections


def test_an_origin_describes_only_the_model_it_was_recorded_for():
    target = {"model": "co-opus", "model_origin": {"model": "co-opus", "origin": EXPLICIT}}
    assert model_origin(target) == EXPLICIT
    assert model_origin({**target, "model": "co-sonnet"}) == model_origin({**target, "model": ""}) == ""
    assert model_origin({"model": "co-opus", "model_default": True}) == DEFAULT
    assert model_origin({"model": "co-opus", "model_origin": "explicit"}) == model_origin(None) == ""
