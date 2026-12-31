"""A silent Claude Code session lapses, resumes when its launcher returns, and ends with its real outcome."""

from datetime import timedelta

import pytest
from sqlalchemy import select

from app.models import AgentPresence, Session
from app.services.agent_gateway.identity import GatewayIdentity
from app.services.agent_gateway.presence_devices import expire_presence
from app.services.agent_gateway.seat_credential import resolve_seat_identity
from app.time_utils import utc_now
from tests.agent_gateway.seat_presence_support import (
    FINALIZE,
    REGISTER,
    SEAT_POLICY,
    _gateway_headers,
    _seat_headers,
    _workspace,
)
from tests.knowledge_evidence_seed_support import seed_member

HEARTBEAT = "/api/v1/agent-gateway/sessions/heartbeat"


async def _start(client, db, *, profile="governed", **body):
    workspace = await _workspace(db, policy=SEAT_POLICY)
    owner = await seed_member(db, workspace_id=workspace, role="member", username="claude-lease-owner")
    await db.commit()
    headers = await _gateway_headers(db, owner, workspace)
    answer = await client.post(REGISTER, json={"profile": profile, **body}, headers=headers)
    assert answer.status_code == 200, answer.text
    return headers, answer.json()


async def _rows(db, headers):
    row = (await db.execute(select(AgentPresence).where(
        AgentPresence.session_key == headers["x-octryx-session"]).execution_options(
            populate_existing=True))).scalar_one()
    return row, await db.get(Session, row.session_id, populate_existing=True)


async def _sweep_after_silence(db, headers, *, heartbeat_age=timedelta(minutes=4)):
    row, _ = await _rows(db, headers)
    now = utc_now()
    row.last_seen_at = now - timedelta(minutes=4)
    row.heartbeat_at = now - heartbeat_age
    await db.commit()
    await expire_presence(db, now=now)
    return await _rows(db, headers)


@pytest.mark.asyncio
async def test_a_silent_claude_session_is_closed(client, db):
    headers, _ = await _start(client, db, heartbeat_lease=True)
    row, session = await _sweep_after_silence(db, headers)
    assert row.state == "stopped" and row.stopped_at is not None
    assert session.status == "cancelled" and session.ended_at is not None
    assert session.metadata_["end_reason"] == "heartbeat_expired"


@pytest.mark.asyncio
@pytest.mark.parametrize(("body", "age"), [
    ({"heartbeat_lease": True}, timedelta(seconds=45)),  # quiet at the prompt, launcher alive
    ({}, timedelta(minutes=4)),  # an older launcher or a device turn never promised heartbeats
])
async def test_an_open_claude_session_is_kept(client, db, body, age):
    headers, _ = await _start(client, db, **body)
    row, session = await _sweep_after_silence(db, headers, heartbeat_age=age)
    assert row.stopped_at is None and session.status == "active" and session.ended_at is None


@pytest.mark.asyncio
async def test_a_returning_launcher_resumes_its_session_and_seat(client, db):
    headers, registered = await _start(client, db, profile="seat", heartbeat_lease=True)
    seat = _seat_headers(headers, registered["seat_credential"])
    row, _ = await _sweep_after_silence(db, headers)
    assert row.stopped_at is not None
    # The first model call after a laptop wakes can come before the first heartbeat.
    assert isinstance(await resolve_seat_identity(db, seat), GatewayIdentity)
    assert (await client.post(HEARTBEAT, headers=headers)).status_code == 200
    row, session = await _rows(db, headers)
    assert row.state == "active" and row.stopped_at is None and row.heartbeat_at is not None
    assert session.status == "active" and session.ended_at is None and "end_reason" not in session.metadata_


@pytest.mark.asyncio
async def test_a_finalized_session_never_resumes(client, db):
    headers, registered = await _start(client, db, profile="seat", heartbeat_lease=True)
    await _sweep_after_silence(db, headers)
    assert (await client.post(FINALIZE, headers=headers, json={"end_reason": "other"})).status_code == 200
    await client.post(HEARTBEAT, headers=headers)
    row, session = await _rows(db, headers)
    assert row.stopped_at is not None and row.seat_credential_hash is None
    assert session.status == "unconfirmed" and "end_reason" not in session.metadata_
    seat = _seat_headers(headers, registered["seat_credential"])
    assert not isinstance(await resolve_seat_identity(db, seat), GatewayIdentity)


@pytest.mark.asyncio
async def test_a_lapsed_codex_session_stays_closed(client, db):
    headers, _ = await _start(client, db, engine="codex", heartbeat_lease=True)
    await _sweep_after_silence(db, headers)
    await client.post(HEARTBEAT, headers=headers)
    row, session = await _rows(db, headers)
    assert row.stopped_at is not None and session.status == "cancelled"


@pytest.mark.asyncio
@pytest.mark.parametrize(("reason", "expected"), [
    ("process_exit", "completed"), ("cancelled", "cancelled"), ("process_error", "failed"),
])
async def test_the_launcher_outcome_corrects_the_session_end_hook(client, db, reason, expected):
    headers, _ = await _start(client, db)
    for body in ({"end_reason": "other", "summary": "hook summary"}, {"end_reason": reason}):
        assert (await client.post(FINALIZE, headers=headers, json=body)).json()["state"] == "finalized"
    _, session = await _rows(db, headers)
    assert session.status == expected and session.metadata_["end_reason"] == reason
    assert session.metadata_["summary"] == "hook summary"
