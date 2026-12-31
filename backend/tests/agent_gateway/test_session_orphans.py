"""Sessions left open without a presence end once they are silent; removing a presence ends its own sessions."""

import uuid
from datetime import timedelta

import pytest
from sqlalchemy import select, update

from app.models import AgentPresence, DeviceJob, Session, ToolCall, UsageEvent, WorkItemClaim
from app.services.agent_gateway.presence_devices import expire_presence
from app.time_utils import utc_now
from tests.agent_board.support import agent, seed_item
from tests.agent_board.work_item_claims_support import _claim
from tests.agent_gateway.seat_presence_support import (
    FINALIZE,
    PRESENCE,
    REGISTER,
    _bearer,
    _gateway_headers,
    _workspace,
)
from tests.knowledge_evidence_seed_support import seed_member

OLD = timedelta(days=8)


@pytest.fixture
async def seat(db):
    workspace = await _workspace(db)
    owner = await seed_member(db, workspace_id=workspace, role="member", username="orphan-owner")
    await db.commit()
    return workspace, owner


async def _open(client, db, seat):
    workspace, owner = seat
    headers = await _gateway_headers(db, owner, workspace)
    answer = await client.post(REGISTER, json={"profile": "governed"}, headers=headers)
    assert answer.status_code == 200, answer.text
    return headers, (await _presence(db, headers)).session_id


async def _presence(db, headers):
    return (await db.execute(select(AgentPresence).where(
        AgentPresence.session_key == headers["x-octryx-session"]).execution_options(
            populate_existing=True))).scalar_one_or_none()


async def _session(db, session_id):
    return await db.get(Session, session_id, populate_existing=True)


async def _orphan(client, db, seat, *, age=OLD):
    headers, session_id = await _open(client, db, seat)
    await db.delete(await _presence(db, headers))
    await _age(db, session_id, age)
    return headers, session_id


async def _age(db, session_id, age):
    then = utc_now() - age
    await db.execute(update(Session).where(Session.id == session_id).values(started_at=then, last_activity_at=then))
    await db.commit()


async def _held_claim(db, seat, headers, key="BRD-1"):
    workspace, owner = seat
    identity = await agent(db, owner, session_key=headers["x-octryx-session"])
    return (await _claim(db, identity, await seed_item(db, workspace, key)))["claim_id"]


async def _remove(client, seat, entry):
    workspace, owner = seat
    return await client.delete(f"{PRESENCE}/{entry}", params={"project_id": workspace}, headers=await _bearer(owner))


def _is_open(session):
    return session.status == "active" and session.ended_at is None


@pytest.mark.asyncio
async def test_a_silent_session_without_presence_ends_unconfirmed_and_frees_its_claims(client, db, seat):
    headers, session_id = await _open(client, db, seat)
    claim_id = await _held_claim(db, seat, headers)
    await db.delete(await _presence(db, headers))
    await _age(db, session_id, OLD)
    await expire_presence(db)
    session = await _session(db, session_id)
    assert session.status == "unconfirmed" and session.ended_at is not None
    assert session.metadata_["end_reason"] == "presence_missing"
    claim = await db.get(WorkItemClaim, claim_id, populate_existing=True)
    assert claim.release_reason == "session_stopped"


@pytest.mark.asyncio
@pytest.mark.parametrize("linked", [True, False])
async def test_a_session_whose_key_still_has_a_presence_is_kept(client, db, seat, linked):
    headers, session_id = await _open(client, db, seat)
    if not linked:
        (await _presence(db, headers)).session_id = None
    await _age(db, session_id, OLD)
    await expire_presence(db)
    assert _is_open(await _session(db, session_id))


@pytest.mark.asyncio
@pytest.mark.parametrize("sign", ["young", "usage", "tool", "device_job"])
async def test_a_session_without_presence_but_with_a_sign_of_life_is_kept(client, db, seat, sign):
    workspace, owner = seat
    _, session_id = await _orphan(client, db, seat, age=timedelta(days=6) if sign == "young" else OLD)
    if sign == "usage":
        db.add(UsageEvent(session_id=session_id, user_id=owner, model="m"))
    elif sign == "tool":
        db.add(ToolCall(session_id=session_id, tool_name="Bash"))
    elif sign == "device_job":
        job = DeviceJob(owner_user_id=owner, session_id=session_id, workspace_id=workspace, folder="/w",
                        profile="governed", status=DeviceJob.STATUS_RUNNING)
        db.add(job)
        await db.flush()
        session = await _session(db, session_id)
        session.metadata_ = {**session.metadata_, "device_job_id": job.id}
    await db.commit()
    await expire_presence(db)
    assert _is_open(await _session(db, session_id))


@pytest.mark.asyncio
async def test_only_gateway_sessions_are_cleaned_up(client, db, seat):
    workspace, owner = seat
    then = utc_now() - OLD
    others = [Session(id=str(uuid.uuid4()), user_id=owner, project_id=workspace, agent_type=kind, status="active",
                      started_at=then, last_activity_at=then, metadata_=metadata)
              for kind, metadata in (("diagnosis", {}), ("external_agent", {"external_source": "other_client"}))]
    db.add_all(others)
    await db.commit()
    await expire_presence(db)
    assert all([_is_open(await _session(db, session.id)) for session in others])


@pytest.mark.asyncio
async def test_a_cleaned_up_session_reopens_when_its_key_registers_again(client, db, seat):
    headers, session_id = await _orphan(client, db, seat)
    await expire_presence(db)
    assert not _is_open(await _session(db, session_id))
    assert (await client.post(REGISTER, json={"profile": "governed"}, headers=headers)).status_code == 200
    await expire_presence(db)
    session = await _session(db, session_id)
    assert _is_open(session) and "end_reason" not in session.metadata_


@pytest.mark.asyncio
async def test_removing_a_presence_ends_its_session_and_leaves_other_devices_alone(client, db, seat):
    removed, removed_id = await _open(client, db, seat)
    kept, kept_id = await _open(client, db, seat)
    (await _presence(db, removed)).device_key = "a" * 32
    (await _presence(db, kept)).device_key = "b" * 32
    await db.commit()
    released, held = await _held_claim(db, seat, removed), await _held_claim(db, seat, kept, "BRD-2")

    assert (await _remove(client, seat, "a" * 32)).status_code == 200
    session = await _session(db, removed_id)
    assert session.status == "unconfirmed" and session.ended_at is not None
    assert session.metadata_["end_reason"] == "presence_removed"
    assert (await db.get(WorkItemClaim, released, populate_existing=True)).release_reason == "session_stopped"
    assert _is_open(await _session(db, kept_id)) and await _presence(db, kept) is not None
    assert (await db.get(WorkItemClaim, held, populate_existing=True)).released_at is None

    # The launcher may still be running: the outcome it reports later stands.
    answer = await client.post(FINALIZE, headers=removed, json={"end_reason": "process_exit"})
    assert answer.json()["outcome"] == "completed"


@pytest.mark.asyncio
async def test_removing_a_presence_keeps_a_confirmed_outcome(client, db, seat):
    headers, session_id = await _open(client, db, seat)
    await client.post(FINALIZE, headers=headers, json={"end_reason": "process_error"})
    ended_at = (await _session(db, session_id)).ended_at
    assert (await _remove(client, seat, (await _presence(db, headers)).device_key)).status_code == 200
    session = await _session(db, session_id)
    assert (session.status, session.ended_at) == ("failed", ended_at)
    assert session.metadata_["end_reason"] == "process_error"
