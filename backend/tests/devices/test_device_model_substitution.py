"""A model outside the Workspace's list is refused; only the Workspace's explicit ``nearest`` replaces it, visibly."""

from __future__ import annotations

import types

import pytest
from sqlalchemy import func, select

from app.models import DeviceJob, Project, Session
from app.services.device_contracts.device_runs_keys import merge_tool_defaults, tool_defaults
from app.services.devices import device_models
from app.services.devices.agent_runtime import POOL_TARGET
from app.services.devices.hub import device_hub
from app.services.devices.runner_queue import claim_waiting
from tests.devices.device_support import RecordingConnection, chat_session, device_with_grant, enable_device_runs
from tests.devices.test_runner_pool import _runners_on  # noqa: F401 - fixture
from tests.devices.test_runner_queue import _busy_runner
from tests.workflow_run_octryx_support import set_tool_defaults

ROWS_URL = "/admin/chat/api/thread-groups"
FOLDER = "/home/sample/src"
COMPANY = tuple(types.SimpleNamespace(alias=alias, display_name=alias) for alias in ("co-sonnet", "co-opus"))


@pytest.fixture(autouse=True)
async def _device_runs_on(db, monkeypatch):
    device_hub.clear()
    await enable_device_runs(db)

    async def admitted(_db, _workspace_id):
        return COMPANY

    monkeypatch.setattr(device_models, "admitted_tool_aliases", admitted)
    yield
    device_hub.clear()


async def _sender(client, db, auth_headers, auth_user):
    device, _ = await device_with_grant(db, auth_user)
    device_hub._connections[device.id] = RecordingConnection(device.id)
    session = await chat_session(db, auth_user)

    def send(model):
        return client.post("/chat/api/send", headers=auth_headers, json={
            "prompt": "Run the tests", "session_id": session.id,
            "execution_target": {"kind": "device", "device_id": device.id, "folder": FOLDER, "profile": "governed",
                                 "model": model}})

    return session, send


def test_an_explicit_choice_is_stored_and_the_default_refuses():
    assert tool_defaults({})["device_models"] == "list_only"
    stored = merge_tool_defaults({}, {"device_models": "nearest"})
    assert stored == {"device_models": "nearest"}
    for choice in ("nearest", "list_only"):
        assert tool_defaults({"tool_defaults": {"device_models": choice}})["device_models"] == choice


@pytest.mark.asyncio
async def test_a_web_turn_with_an_unknown_model_is_refused_by_default(client, db, auth_headers, auth_user):
    session, send = await _sender(client, db, auth_headers, auth_user)

    refused = await send("totally-unknown")

    assert refused.status_code == 403, refused.text
    assert refused.json()["detail"]["reason"] == "device_model_not_allowed"
    assert (await db.execute(select(func.count()).select_from(DeviceJob))).scalar_one() == 0
    await db.refresh(session)
    assert "execution_target" not in (session.metadata_ or {})


@pytest.mark.asyncio
async def test_an_opted_in_replacement_names_the_requested_and_the_chosen_model(client, db, auth_headers, auth_user):
    session, send = await _sender(client, db, auth_headers, auth_user)
    await set_tool_defaults(db, session.project_id, device_models="nearest")
    await db.commit()

    assert (await send("co-opus-9")).status_code == 200

    job = (await db.execute(select(DeviceJob))).scalar_one()
    await db.refresh(session)
    target = session.metadata_["execution_target"]
    assert (job.turn_model, target["model"], target["model_requested"]) == ("co-opus", "co-opus", "co-opus-9")
    listed = (await client.get(ROWS_URL, params={"project_id": session.project_id}, headers=auth_headers)).json()["sessions"]
    row = next(row for row in listed if row["id"] == session.id)["executionTarget"]
    assert (row["model"], row["modelRequested"]) == ("co-opus", "co-opus-9")


@pytest.mark.asyncio
async def test_an_admitted_model_reports_no_replacement(client, db, auth_headers, auth_user):
    session, send = await _sender(client, db, auth_headers, auth_user)
    assert (await send("co-sonnet")).status_code == 200
    await db.refresh(session)
    assert "model_requested" not in session.metadata_["execution_target"]


@pytest.mark.asyncio
async def test_a_tie_takes_the_first_listed_model(db, auth_user):
    project = (await db.execute(select(Project).where(Project.name == "acme-orders"))).scalar_one()
    await set_tool_defaults(db, project.id, device_models="nearest")
    chosen, refused = await device_models.admitted_device_model(
        db, user_id=auth_user.id, workspace_id=project.id, profile="governed", device_id="", model="co-other")
    listed = await device_models.device_model_options(db, user_id=auth_user.id, workspace_id=project.id,
                                                      profile="governed")
    assert (chosen, refused) == (listed.models[0].id, None)


@pytest.mark.asyncio
async def test_a_waiting_turn_replaced_at_its_claim_keeps_the_requested_model(client, db, auth_headers, auth_user):
    runner, project, holder = await _busy_runner(client, db)
    await set_tool_defaults(db, project.id, device_models="nearest")
    sent = await client.post("/chat/api/send", headers=auth_headers, json={
        "prompt": "Fix the add function", "project_id": project.id,
        "execution_target": {**POOL_TARGET, "model": "co-opus-9"}})
    assert sent.status_code == 200, sent.text
    holder.status = "idle"
    await db.flush()
    [job] = await claim_waiting(db, runner)
    target = (await db.get(Session, job.session_id)).metadata_["execution_target"]
    assert (job.turn_model, target["model"], target["model_requested"]) == ("co-opus", "co-opus", "co-opus-9")
