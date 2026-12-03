from __future__ import annotations

import pytest
from sqlalchemy import select

from app.models import UsageEvent
from tests.flow_seat_support import DESCRIPTION, allow_seat, seat_device_of, seat_side  # noqa: F401 - fixture
from tests.flow_support import tickets  # noqa: F401 - fixture
from tests.test_flow_generation import DAILY, GENERATE, answers  # noqa: F401 - fixture
from tests.test_flows_api import _person


@pytest.mark.asyncio
async def test_the_seat_writes_the_same_prompts_as_the_gateway_and_counts_its_usage_on_the_seat(
    client, db, tickets, answers, seat_side,  # noqa: F811
):
    user, headers, workspace_id = await _person(client, db, "member")
    user_id = user.id
    await db.commit()
    body = {"workspace_id": workspace_id, "description": DESCRIPTION}
    answers.queue = [DAILY]
    assert (await client.post(GENERATE, json=body, headers=headers)).status_code == 200
    [[system, message]] = answers.calls

    await seat_device_of(db, user_id)
    seat_side.db = db
    generated = await client.post(GENERATE, json={**body, "use_seat": True}, headers=headers)
    assert generated.status_code == 200, generated.text
    assert ([block["kind"] for block in generated.json()["blocks"]], generated.json()["valid"]) == (
        ["gather", "compose", "approval"], True)
    assert len(answers.calls) == 1  # the gateway was not asked again
    [request] = seat_side.requests
    assert (request["system"], request["user"]) == (system["content"], message["content"])
    assert seat_side.offers == [{"workflow_run_id": None, "review_call": True}]  # the launcher's tool-less call
    assert seat_side.purposes == ["flow_generation"]
    assert seat_side.held and not any(seat_side.held)
    usage = (await db.execute(select(UsageEvent).where(UsageEvent.dispatch_owner == "flow_generate",
                                                       UsageEvent.provider == "anthropic_seat"))).scalar_one()
    assert (float(usage.cost), usage.tokens_in, usage.cost_source) == (0.0, 700, "seat_subscription")


@pytest.mark.asyncio
async def test_without_a_usable_seat_the_answer_says_what_to_set_up_and_no_model_is_asked(
    client, db, tickets, answers, seat_side,  # noqa: F811
):
    user, headers, workspace_id = await _person(client, db, "member")
    user_id = user.id
    await db.commit()
    seat_side.db = db
    body = {"workspace_id": workspace_id, "description": DESCRIPTION, "use_seat": True}
    none = await client.post(GENERATE, json=body, headers=headers)
    assert none.status_code == 409
    detail = none.json()["detail"]
    assert (detail["state"], detail["code"], detail["reason"]) == ("needs_configuration", "seat_required",
                                                                   "seat_no_device")
    assert "Connect a device" in detail["message"]
    await seat_device_of(db, user_id, profiles=("governed",), name="A-Mac")
    assert (await client.post(GENERATE, json=body, headers=headers)).json()["detail"]["reason"] == (
        "seat_profile_not_on_device")
    await seat_device_of(db, user_id, name="B-Mac")  # checked last: its reason is the one given
    seat_side.reachable = False
    assert (await client.post(GENERATE, json=body, headers=headers)).json()["detail"]["reason"] == (
        "seat_device_offline")
    assert (answers.calls, seat_side.turns) == ([], 0)


@pytest.mark.asyncio
async def test_a_seat_that_does_not_answer_is_an_explicit_refusal_to_try_again_never_the_gateway(
    client, db, tickets, answers, seat_side, monkeypatch,  # noqa: F811
):
    import app.services.flows.generation_ask as generation_ask

    user, headers, workspace_id = await _person(client, db, "member")
    user_id = user.id

    await db.commit()
    await seat_device_of(db, user_id)
    seat_side.db, seat_side.answering = db, False
    monkeypatch.setattr(generation_ask, "FLOW_SEAT_TIMEOUT_SECONDS", 0)
    body = {"workspace_id": workspace_id, "description": DESCRIPTION, "use_seat": True}
    timed_out = await client.post(GENERATE, json=body, headers=headers)
    assert timed_out.status_code == 409
    assert (timed_out.json()["detail"]["code"], timed_out.json()["detail"]["reason"]) == (
        "flow_generation_unavailable", "seat_timeout")
    assert "try again" in timed_out.json()["detail"]["message"]
    assert answers.calls == []


@pytest.mark.asyncio
async def test_the_gateway_is_the_default_and_a_seat_not_allowed_or_not_a_boolean_is_refused_before_any_call(
    client, db, tickets, answers, seat_side,  # noqa: F811
):
    user, headers, workspace_id = await _person(client, db, "member")
    user_id = user.id
    await db.commit()
    await seat_device_of(db, user_id)
    seat_side.db = db
    body = {"workspace_id": workspace_id, "description": DESCRIPTION}
    answers.queue = [DAILY, DAILY]
    for default in (body, {**body, "use_seat": False}):
        assert (await client.post(GENERATE, json=default, headers=headers)).status_code == 200
    assert (len(answers.calls), seat_side.turns) == (2, 0)
    flow_settings = f"/api/v1/team-flows/settings?workspace_id={workspace_id}"
    assert (await client.get(flow_settings, headers=headers)).json()["seat_generation_allowed"] is True

    await allow_seat(db, False)
    assert (await client.get(flow_settings, headers=headers)).json()["seat_generation_allowed"] is False
    denied = await client.post(GENERATE, json={**body, "use_seat": True}, headers=headers)
    assert denied.status_code == 403
    assert (denied.json()["detail"]["code"], denied.json()["detail"]["state"]) == ("seat_generation_not_allowed",
                                                                                   "denied")
    assert denied.json()["detail"]["message"]
    for invalid in ("yes", 1, None):
        refused = await client.post(GENERATE, json={**body, "use_seat": invalid}, headers=headers)
        assert (refused.status_code, refused.json()["detail"]["code"]) == (422, "flow_use_seat_invalid")
    assert (len(answers.calls), seat_side.turns) == (2, 0)


@pytest.mark.asyncio
async def test_the_admin_allows_or_closes_seat_generation_and_a_non_boolean_is_refused(admin_client):
    settings = "/admin/chat/api/panel/runtime-settings"
    assert (await admin_client.get(settings)).json()["allow_seat_generation"] is True
    unknown = await admin_client.put(settings, json={"allow_seat_generation": "no"})
    assert unknown.status_code == 400
    assert unknown.json()["detail"]["code"] == "invalid_runtime_setting"
    assert (await admin_client.get(settings)).json()["allow_seat_generation"] is True
    assert (await admin_client.put(settings, json={"allow_seat_generation": False})).status_code == 200
    assert (await admin_client.get(settings)).json()["allow_seat_generation"] is False
    assert (await admin_client.put(settings, json={"allow_seat_generation": True})).status_code == 200
    assert (await admin_client.get(settings)).json()["allow_seat_generation"] is True
