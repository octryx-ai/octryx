from datetime import timedelta

import pytest
from sqlalchemy import select

from app.models import AgentPresence, Session, WorkItemClaim
from app.services.agent_gateway.presence_devices import expire_presence
from app.time_utils import utc_now
from tests.agent_board.support import agent, seed_item
from tests.agent_board.work_item_claims_support import _claim
from tests.agent_gateway.seat_presence_support import REGISTER, _gateway_headers, _workspace
from tests.knowledge_evidence_seed_support import seed_member


@pytest.mark.asyncio
async def test_expiry_only_closes_opted_in_codex_sessions_silent_for_two_minutes(client, db):
    workspace = await _workspace(db)
    owner = await seed_member(db, workspace_id=workspace, role="member", username="lease-owner")
    await db.commit()
    rows = {}
    for key in ("lost", "live", "recent", "legacy", "other"):
        headers = await _gateway_headers(db, owner, workspace)
        body = {"profile": "governed", "client": "octryx-claude"}
        if key != "other":
            body["engine"] = "codex"
        if key not in ("legacy", "other"):  # Claude Code with a lease: test_claude_lease.py
            body["heartbeat_lease"] = True
        response = await client.post(REGISTER, json=body, headers=headers)
        assert response.status_code == 200, response.text
        row = (await db.execute(select(AgentPresence).where(
            AgentPresence.session_key == headers["x-octryx-session"]))).scalar_one()
        rows[key] = row
    identity = await agent(db, owner, session_key=rows["lost"].session_key)
    claimed = await _claim(db, identity, await seed_item(db, workspace))
    now = utc_now()
    for key, row in rows.items():
        row.last_seen_at = row.registered_at = now - timedelta(minutes=4)
        if key == "live":
            row.heartbeat_at = now - timedelta(seconds=45)
        if key == "recent":
            row.heartbeat_at = now - timedelta(minutes=3)
            row.last_seen_at = now - timedelta(seconds=10)
        if key == "lost":
            row.seat_credential_hash = "expired"
            row.last_text = "transient"
    await db.commit()
    await expire_presence(db, now=now)
    claim = await db.get(WorkItemClaim, claimed["claim_id"], populate_existing=True)
    assert claim.released_at is not None and claim.release_reason == "session_stopped"
    for key, row in rows.items():
        await db.refresh(row)
        session = await db.get(Session, row.session_id, populate_existing=True)
        if key == "lost":
            assert row.state == "stopped" and row.stopped_at is not None
            assert row.seat_credential_hash is None and row.last_text is None
            assert session.ended_at is not None and session.status != "active"
            assert session.metadata_["end_reason"] == "heartbeat_expired"
        else:
            assert row.stopped_at is None and session.ended_at is None


@pytest.mark.asyncio
@pytest.mark.parametrize(("reason", "expected"), [
    ("process_exit", "completed"), ("cancelled", "cancelled"), ("process_error", "failed"),
])
async def test_codex_finalization_records_the_exit_without_a_transcript(client, db, reason, expected):
    workspace = await _workspace(db)
    owner = await seed_member(db, workspace_id=workspace, role="member", username="exit-owner")
    await db.commit()
    headers = await _gateway_headers(db, owner, workspace)
    registered = await client.post(REGISTER, headers=headers, json={
        "profile": "governed", "engine": "codex", "heartbeat_lease": True})
    assert registered.status_code == 200
    response = await client.post("/api/v1/agent-gateway/sessions/finalize", headers=headers,
                                 json={"end_reason": reason})
    assert response.json()["state"] == "finalized"
    row = (await db.execute(select(AgentPresence).where(
        AgentPresence.session_key == headers["x-octryx-session"]))).scalar_one()
    session = await db.get(Session, row.session_id, populate_existing=True)
    assert session.status == expected and session.metadata_["end_reason"] == reason
    assert row.stopped_at is not None
