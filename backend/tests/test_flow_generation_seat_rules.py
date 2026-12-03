from __future__ import annotations

import pytest
from sqlalchemy import func, select

from app.models import DeviceJob, Session, UsageEvent
from tests.flow_seat_support import DESCRIPTION, seat_device_of, seat_side  # noqa: F401 - fixture
from tests.flow_support import tickets  # noqa: F401 - fixture
from tests.test_flow_generation import COMPOSE, GENERATE, answers  # noqa: F401 - fixture
from tests.test_flows_api import _person


async def _seat_thread_with_job(db, user_id: str, workspace_id: str, device, purpose: str) -> Session:
    thread = Session(user_id=user_id, project_id=workspace_id, status="active", origin="chat",
                     metadata_={"purpose": purpose})
    db.add(thread)
    await db.flush()
    db.add(DeviceJob(device_id=device.id, owner_user_id=user_id, session_id=thread.id, folder="/Users/dev/code",
                     profile="seat", status="running", turn_state="sent", turn_id=f"t-{thread.id}"))
    await db.flush()
    return thread


@pytest.mark.asyncio
async def test_a_flow_generation_seat_call_takes_a_device_slot_and_a_full_device_is_refused_by_name(
    client, db, tickets, answers, seat_side,  # noqa: F811
):
    from app.services.devices.dispatch_gate import _no_free_slot
    from app.services.devices.jobs import counted_job_count

    user, headers, workspace_id = await _person(client, db, "member")
    user_id = user.id

    await db.commit()
    device = await seat_device_of(db, user_id)
    device.max_parallel_jobs = 1
    await _seat_thread_with_job(db, user_id, workspace_id, device, "workflow_run_review")
    assert await counted_job_count(db, device.id) == 0  # the reviewer's seat call keeps its own exemption
    await _seat_thread_with_job(db, user_id, workspace_id, device, "flow_generation")
    assert await counted_job_count(db, device.id) == 1
    waiting = Session(user_id=user_id, project_id=workspace_id, status="active", origin="chat",
                      metadata_={"purpose": "flow_generation"})
    db.add(waiting)
    await db.commit()
    assert await _no_free_slot(db, device, waiting.id)  # the dispatch gate then refuses with device_busy

    seat_side.db, seat_side.refuse, seat_side.refuse_state = db, "device_busy", "needs_configuration"
    busy = await client.post(GENERATE, json={"workspace_id": workspace_id, "description": DESCRIPTION,
                                             "use_seat": True}, headers=headers)
    assert busy.status_code == 409
    detail = busy.json()["detail"]
    assert (detail["state"], detail["code"], detail["reason"]) == ("needs_configuration", "seat_refused",
                                                                   "seat_refused:device_busy")
    assert "parallel jobs" in detail["message"] and "try again" not in detail["message"]
    assert answers.calls == []


@pytest.mark.asyncio
async def test_a_policy_refusal_names_the_setting_instead_of_asking_to_try_again(
    client, db, tickets, answers, seat_side,  # noqa: F811
):
    user, headers, workspace_id = await _person(client, db, "member")
    user_id = user.id
    await db.commit()
    await seat_device_of(db, user_id)
    seat_side.db, seat_side.refuse, seat_side.refuse_state = db, "seat_mode_forbidden", "denied"
    refused = await client.post(GENERATE, json={"workspace_id": workspace_id, "description": DESCRIPTION,
                                                "use_seat": True}, headers=headers)
    assert refused.status_code == 403
    detail = refused.json()["detail"]
    assert (detail["state"], detail["code"], detail["reason"]) == ("denied", "seat_refused",
                                                                   "seat_refused:seat_mode_forbidden")
    assert "Data classification card" in detail["message"] and "try again" not in detail["message"]
    assert answers.calls == []


@pytest.mark.asyncio
async def test_flows_wait_on_the_seat_for_their_own_shorter_timeout(client, db, tickets, monkeypatch):  # noqa: F811
    import app.services.devices.seat_call as seat_call
    from app.services.devices.seat_call import CALL_TIMEOUT_SECONDS, SeatCallAnswer
    from app.services.flows import generation_ask

    person, _headers, workspace_id = await _person(client, db, "member")

    await db.commit()
    await seat_device_of(db, person.id)
    asked = []

    async def recorded(_db, **kwargs):
        asked.append(kwargs)
        return SeatCallAnswer(text='{"blocks": []}', usage={"input_tokens": 1, "output_tokens": 1}, model="m")

    monkeypatch.setattr(seat_call, "seat_call", recorded)
    monkeypatch.setattr("app.services.devices.hub.device_hub.reachable", lambda device: True)
    ask = await generation_ask.seat_ask(db, user=person, workspace_id=workspace_id, session_id="")
    assert await ask("s", "u") == {"blocks": []}
    assert asked[0]["timeout"] == generation_ask.FLOW_SEAT_TIMEOUT_SECONDS == 90 < CALL_TIMEOUT_SECONDS


@pytest.mark.asyncio
async def test_the_seat_model_follows_the_workspace_seat_models_and_none_of_the_engine_is_refused(
    client, db, tickets, answers, seat_side, monkeypatch,  # noqa: F811
):
    from app.services.agent_gateway import seat_policy
    from app.services.agent_gateway.seat_policy import SeatDecision

    admitted = {"models": ("claude-other-5-5",)}

    async def decision(_db, _workspace_id, **_kwargs):
        return SeatDecision(True, models=admitted["models"])

    monkeypatch.setattr(seat_policy, "workspace_seat_decision", decision)
    user, headers, workspace_id = await _person(client, db, "member")
    user_id = user.id
    await db.commit()
    await seat_device_of(db, user_id)
    seat_side.db = db
    body = {"workspace_id": workspace_id, "description": DESCRIPTION, "use_seat": True}
    assert (await client.post(GENERATE, json=body, headers=headers)).status_code == 200
    assert seat_side.requests[0]["model"] == "claude-other-5-5"

    admitted["models"] = ("gpt-5.5",)
    refused = await client.post(GENERATE, json=body, headers=headers)
    assert refused.status_code == 409
    detail = refused.json()["detail"]
    assert (detail["state"], detail["code"], detail["reason"], detail["admitted"]) == (
        "needs_configuration", "seat_required", "seat_model_not_admitted", ["gpt-5.5"])
    assert seat_side.turns == 1 and answers.calls == []


async def _left_behind(db, user_id: str) -> tuple[int, int]:
    sessions = await db.scalar(select(func.count()).select_from(Session).where(Session.user_id == user_id,
                                                                               Session.origin == "flow"))
    usage = await db.scalar(select(func.count()).select_from(UsageEvent).where(
        UsageEvent.user_id == user_id, UsageEvent.dispatch_owner == "flow_generate"))
    return sessions, usage


@pytest.mark.asyncio
async def test_a_refusal_before_any_call_leaves_nothing_and_one_after_a_recorded_call_keeps_it(
    client, db, tickets, answers, seat_side, monkeypatch,  # noqa: F811
):
    import app.services.flows.generation_ask as generation_ask

    user, headers, workspace_id = await _person(client, db, "member")
    user_id = user.id
    await db.commit()
    body = {"workspace_id": workspace_id, "description": DESCRIPTION, "use_seat": True}
    assert (await client.post(GENERATE, json=body, headers=headers)).json()["detail"]["code"] == "seat_required"
    assert await _left_behind(db, user_id) == (0, 0)

    await seat_device_of(db, user_id)
    seat_side.db, seat_side.answer, seat_side.answers_left = db, {"blocks": [COMPOSE]}, 1  # refused, then silent
    monkeypatch.setattr(generation_ask, "FLOW_SEAT_TIMEOUT_SECONDS", 0)
    late = await client.post(GENERATE, json=body, headers=headers)
    assert (late.status_code, late.json()["detail"]["reason"]) == (409, "seat_timeout")
    assert seat_side.turns == 2
    assert await _left_behind(db, user_id) == (1, 1)  # the first attempt's call stays recorded
