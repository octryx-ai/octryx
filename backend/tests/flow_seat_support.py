from __future__ import annotations

import json
import uuid
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app.models import DeviceJob, Session, UserDevice
from tests.test_flow_generation import DAILY

DESCRIPTION = "every morning: what happened, what is planned, who does what, problems"


@pytest.fixture
def seat_side(monkeypatch):
    import app.services.devices.chat_turn as chat_turn
    import app.services.devices.seat_call as seat_call
    import app.services.workflow_runs.review.seat_control as seat_control
    from app.services.devices.hub import device_hub
    from app.services.devices.job_events import apply_event
    from app.services.devices.jobs import start_turn
    from app.services.devices.jobs_channel import _thread_run

    state = SimpleNamespace(db=None, reachable=True, refuse="", refuse_state="denied", answering=True, answer=DAILY,
                            turns=0, offers=[], purposes=[], requests=[], held=[], answers_left=None)
    monkeypatch.setattr(device_hub, "reachable", lambda device: state.reachable)

    async def start_device_turn(db, *, user_id, prompt, target, session_id="", fresh_session=False, **_kwargs):
        state.turns += 1
        if state.refuse:
            return chat_turn.DeviceTurnRefusal(state.refuse_state, state.refuse, 403)
        thread = await db.get(Session, session_id)
        device = await db.get(UserDevice, target["device_id"])
        job = await start_turn(db, owner_user_id=user_id, device=device, session_id=thread.id,
                               workspace_id=thread.project_id, folder=target["folder"], profile=target["profile"],
                               prompt=prompt, model=target["model"], fresh_session=fresh_session)
        return chat_turn.DeviceTurnStarted(session=thread, job_id=job.id)

    async def device_answers(_seconds):
        db = state.db
        state.held.append(db.in_transaction())  # the request holds no transaction while it waits
        job = (await db.execute(select(DeviceJob).where(DeviceJob.turn_state == "pending"))).scalars().first()
        if job is None or not state.answering or state.answers_left == 0:
            return
        if state.answers_left is not None:
            state.answers_left -= 1
        state.offers.append(await _thread_run(db, job))
        job.turn_state = "sent"
        gateway = Session(user_id=job.owner_user_id, project_id=job.workspace_id, status="active",
                          origin="model_gateway", metadata_={})
        db.add(gateway)
        await db.flush()
        assert await seat_control.mark_review_session(db, gateway, job.id, job.owner_user_id)
        state.purposes.append(gateway.metadata_["purpose"])
        request = await seat_control.review_request_for(db, gateway, job.owner_user_id)
        state.requests.append(request)
        assert await seat_control.store_review_answer(db, gateway, job.owner_user_id, {
            "turn_id": request["turn_id"], "text": json.dumps(state.answer), "model": request["model"],
            "usage": {"input_tokens": 700, "output_tokens": 90}}) is None
        await apply_event(db, job, "turn_finished", {"turn_id": job.turn_id, "status": "success"}, limits={})
        await db.commit()

    monkeypatch.setattr(chat_turn, "start_device_turn", start_device_turn)
    monkeypatch.setattr(seat_call, "wait_a_moment", device_answers)
    return state


async def allow_seat(db, allowed: bool) -> None:
    from app.services.flows.generation_setting import CONFIG_KEY
    from app.services.system_config.values import set_system_config_value

    await set_system_config_value(db, key=CONFIG_KEY, value="true" if allowed else "false")
    await db.commit()


async def seat_device_of(db, owner_id: str, profiles=("seat",), name: str = "Mac") -> UserDevice:
    device = UserDevice(owner_user_id=owner_id, name=name, name_key=f"mac-{uuid.uuid4().hex[:6]}", os="macos",
                        public_key="k", profiles=list(profiles), folders=["/Users/dev/code"])
    db.add(device)
    await db.commit()
    return device
