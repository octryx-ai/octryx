"""A session's outcome is what its launcher confirmed; an expired session ends with its presence."""

from datetime import timedelta

import pytest
from sqlalchemy import select

from app.models import AgentPresence, Session, WorkItemClaim
from app.services.agent_gateway.presence_devices import expire_presence
from app.time_utils import utc_now
from tests.agent_board.support import agent, seed_item
from tests.agent_board.work_item_claims_support import _claim
from tests.agent_gateway.seat_presence_support import FINALIZE, REGISTER, _gateway_headers, _workspace
from tests.knowledge_evidence_seed_support import seed_member


@pytest.fixture
async def seat(db):
    workspace = await _workspace(db)
    owner = await seed_member(db, workspace_id=workspace, role="member", username="outcome-owner")
    await db.commit()
    return workspace, owner


async def _open(client, db, seat, **body):
    workspace, owner = seat
    headers = await _gateway_headers(db, owner, workspace)
    answer = await client.post(REGISTER, json={"profile": "governed", **body}, headers=headers)
    assert answer.status_code == 200, answer.text
    row = await _presence(db, headers)
    return headers, row.session_id


async def _presence(db, headers):
    return (await db.execute(select(AgentPresence).where(
        AgentPresence.session_key == headers["x-octryx-session"]).execution_options(
            populate_existing=True))).scalar_one_or_none()


async def _session(db, session_id):
    return await db.get(Session, session_id, populate_existing=True)


async def _finalize(client, headers, **body):
    answer = await client.post(FINALIZE, headers=headers, json=body)
    assert answer.status_code == 200, answer.text
    return answer.json()


async def _expire(db, headers, *, seen=timedelta(days=8), heartbeat=None):
    now = utc_now()
    row = await _presence(db, headers)
    row.last_seen_at = now - seen
    row.heartbeat_at = None if heartbeat is None else now - heartbeat
    await db.commit()
    await expire_presence(db, now=now)


@pytest.mark.asyncio
@pytest.mark.parametrize("body", [{}, {"end_reason": "other"}, {"end_reason": "logout"}, {"end_reason": ["x"]}])
async def test_an_end_without_a_launcher_outcome_is_unconfirmed(client, db, seat, body):
    headers, session_id = await _open(client, db, seat)
    answer = await _finalize(client, headers, **body)
    session = await _session(db, session_id)
    assert (answer["state"], answer["outcome"]) == ("finalized", "unconfirmed")
    assert session.status == "unconfirmed" and session.ended_at is not None
    assert "end_reason" not in session.metadata_


@pytest.mark.asyncio
@pytest.mark.parametrize("late", ["process_exit", "process_error", "other"])
async def test_a_late_finalization_keeps_the_confirmed_outcome(client, db, seat, late):
    headers, session_id = await _open(client, db, seat)
    assert (await _finalize(client, headers, end_reason="cancelled"))["outcome"] == "cancelled"
    assert (await _finalize(client, headers, end_reason=late))["outcome"] == "cancelled"
    session = await _session(db, session_id)
    assert session.status == "cancelled" and session.metadata_["end_reason"] == "cancelled"


@pytest.mark.asyncio
async def test_a_late_finalization_leaves_the_next_turns_session_open(client, db, seat):
    first, first_id = await _open(client, db, seat)
    second, second_id = await _open(client, db, seat)
    await _finalize(client, first, end_reason="process_error")
    assert (await _session(db, first_id)).status == "failed"
    session = await _session(db, second_id)
    assert session.status == "active" and session.ended_at is None
    assert (await _presence(db, second)).stopped_at is None


@pytest.mark.asyncio
async def test_a_stale_session_without_heartbeats_ends_with_its_presence(client, db, seat):
    headers, session_id = await _open(client, db, seat)
    workspace, owner = seat
    identity = await agent(db, owner, session_key=headers["x-octryx-session"])
    claimed = await _claim(db, identity, await seed_item(db, workspace))
    await _expire(db, headers)
    session = await _session(db, session_id)
    assert await _presence(db, headers) is None
    assert session.status == "unconfirmed" and session.ended_at is not None
    assert session.metadata_["end_reason"] == "presence_expired"
    claim = await db.get(WorkItemClaim, claimed["claim_id"], populate_existing=True)
    assert claim.release_reason == "session_stopped"


@pytest.mark.asyncio
@pytest.mark.parametrize("ages", [
    {"seen": timedelta(days=6)},
    {"seen": timedelta(days=8), "heartbeat": timedelta(seconds=45)},  # an idle terminal, launcher alive
])
async def test_a_session_with_a_recent_sign_of_life_is_kept(client, db, seat, ages):
    headers, session_id = await _open(client, db, seat)
    await _expire(db, headers, **ages)
    session = await _session(db, session_id)
    assert await _presence(db, headers) is not None
    assert session.status == "active" and session.ended_at is None


@pytest.mark.asyncio
async def test_expiry_keeps_a_confirmed_outcome(client, db, seat):
    headers, session_id = await _open(client, db, seat)
    await _finalize(client, headers, end_reason="process_exit")
    row = await _presence(db, headers)
    row.stopped_at = utc_now() - timedelta(days=8)
    await _expire(db, headers)
    session = await _session(db, session_id)
    assert await _presence(db, headers) is None
    assert session.status == "completed" and session.metadata_["end_reason"] == "process_exit"


@pytest.mark.asyncio
async def test_an_expired_session_reopens_when_its_key_registers_again(client, db, seat):
    headers, session_id = await _open(client, db, seat)
    await _expire(db, headers)
    assert (await client.post(REGISTER, json={"profile": "governed"}, headers=headers)).status_code == 200
    session = await _session(db, session_id)
    assert session.status == "active" and session.ended_at is None and "end_reason" not in session.metadata_
    assert (await _finalize(client, headers, end_reason="process_exit"))["outcome"] == "completed"
