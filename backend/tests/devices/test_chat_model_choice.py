"""A chat send says whether the person chose its model; the model name alone never says so."""

from __future__ import annotations

import pytest

from app.models import Session
from app.services.devices.agent_runtime import POOL_TARGET
from app.services.devices.model_origin import DEFAULT, EXPLICIT, PHASE, model_fields, model_origin
from app.services.devices.runner_queue import claim_waiting
from tests.devices.test_device_model_origin import _default_model, _job, _target
from tests.devices.test_device_model_substitution import _device_runs_on, _sender  # noqa: F401 - autouse fixture
from tests.devices.test_runner_pool import _runners_on  # noqa: F401 - fixture


async def _post(client, headers, project, **target):
    return await client.post("/chat/api/send", headers=headers, json={
        "prompt": "Fix the add function", "project_id": project.id,
        **({"session_id": target.pop("session_id")} if "session_id" in target else {}),
        "execution_target": {**POOL_TARGET, **target}})


async def _finished_default_turn(client, db, headers, user):
    runner, project, job = await _default_model(client, db, headers, user)
    job.status, job.turn_state = "idle", "done"
    await db.flush()
    return runner, project, job, await _target(db, job.session_id)


@pytest.mark.asyncio
@pytest.mark.parametrize("extra, origin", [
    ({"model_chosen": True}, EXPLICIT), ({"model_chosen": False}, DEFAULT), ({}, DEFAULT)])
async def test_choosing_the_recorded_default_is_a_choice(client, db, auth_headers, auth_user, extra, origin):
    _runner, project, job, recorded = await _finished_default_turn(client, db, auth_headers, auth_user)
    sent = await _post(client, auth_headers, project, session_id=job.session_id, model=recorded["model"], **extra)
    assert sent.status_code == 200, sent.text
    after = await _target(db, job.session_id)
    assert (after["model"], model_origin(after)) == (recorded["model"], origin)
    assert "model_chosen" not in after


@pytest.mark.asyncio
@pytest.mark.parametrize("chosen, origin", [(True, EXPLICIT), (False, DEFAULT)])
async def test_a_queued_send_keeps_the_choice_until_its_claim(client, db, auth_headers, auth_user, chosen, origin):
    runner, project, job, recorded = await _finished_default_turn(client, db, auth_headers, auth_user)
    runner.paused = True
    await db.flush()
    sent = await _post(client, auth_headers, project, session_id=job.session_id, model=recorded["model"],
                       model_chosen=chosen)
    assert sent.status_code == 200, sent.text
    assert model_origin(await _target(db, job.session_id)) == origin
    runner.paused = False
    await db.flush()
    [claimed] = await claim_waiting(db, runner)
    after = (await db.get(Session, claimed.session_id)).metadata_["execution_target"]
    assert (after["model"], model_origin(after)) == (recorded["model"], origin)


@pytest.mark.asyncio
async def test_a_choice_without_a_model_is_the_default(client, db, auth_headers, auth_user):
    _runner, project, job, recorded = await _finished_default_turn(client, db, auth_headers, auth_user)
    sent = await _post(client, auth_headers, project, session_id=job.session_id, model="", model_chosen=True)
    assert sent.status_code == 200, sent.text
    after = await _target(db, job.session_id)
    assert (after["model"], model_origin(after)) == (recorded["model"], DEFAULT)


@pytest.mark.asyncio
@pytest.mark.parametrize("extra", [
    {"model_origin": {"model": "co-opus", "origin": "explicit"}}, {"model_origin": "explicit"},
    {"model_chosen": "explicit"}, {"model_chosen": "true"}, {"model_chosen": 1}, {"model_chosen": None}])
async def test_a_client_cannot_send_an_origin_of_its_own(client, db, auth_headers, auth_user, extra):
    session, _send = await _sender(client, db, auth_headers, auth_user)
    sent = await client.post("/chat/api/send", headers=auth_headers, json={
        "prompt": "Run the tests", "session_id": session.id,
        "execution_target": {**POOL_TARGET, "model": "co-opus", **extra}})
    assert sent.status_code == 422, sent.text


@pytest.mark.asyncio
async def test_a_choice_does_not_admit_a_model_outside_the_workspace(client, db, auth_headers, auth_user):
    _runner, project, job, recorded = await _finished_default_turn(client, db, auth_headers, auth_user)
    refused = await _post(client, auth_headers, project, session_id=job.session_id, model="totally-unknown",
                          model_chosen=True)
    assert (refused.status_code, refused.json()["detail"]["reason"]) == (403, "device_model_not_allowed")
    assert await _target(db, job.session_id) == recorded


@pytest.mark.asyncio
@pytest.mark.parametrize("model, chosen, origin", [
    ("co-sonnet", False, PHASE), ("co-sonnet", True, EXPLICIT), ("co-opus", False, DEFAULT)])
async def test_a_chat_turn_after_a_phase_model(client, db, auth_headers, auth_user, model, chosen, origin):
    _runner, project, job, recorded = await _finished_default_turn(client, db, auth_headers, auth_user)
    session = await db.get(Session, job.session_id)
    kept = {"model": "co-opus", "origin": DEFAULT}
    session.metadata_ = {**session.metadata_, "execution_target": {
        **recorded, **model_fields("co-sonnet", origin=PHASE, kept=kept)}}
    await db.flush()
    sent = await _post(client, auth_headers, project, session_id=session.id, model=model, model_chosen=chosen)
    assert sent.status_code == 200, sent.text
    after = await _target(db, session.id)
    assert (after["model"], model_origin(after)) == (model, origin)
    assert after["model_origin"].get("kept") == (kept if origin == PHASE else None)
    assert (await _job(db, auth_user)).turn_model == model
