"""Who may read and write a chat session, and which turn an approval holds, on a real database."""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest
from fastapi import HTTPException

from app.models import Approval, Message, Session, SessionAccess, SessionCollaborator, User
from app.services.session_contracts.access import (
    get_session_access_role,
    list_accessible_sessions,
    require_session_access,
)
from app.services.session_contracts.paused_turns import (
    PAUSED_TURNS_METADATA_KEY,
    PausedTurn,
    TurnNotResumable,
    begin_chat_turn,
    end_chat_turn,
    hold_turn_for_approval,
    require_approval_decision_access,
    take_paused_turn,
)
from app.time_utils import utc_now


async def _session(db) -> Session:
    db.add_all([User(id=name, username=name, email=f"{name}@example.com", password_hash="synthetic")
                for name in ("owner", "observer", "writer", "guest", "stranger")])
    await db.flush()
    session = Session(id="s1", user_id="owner", metadata_={})
    db.add(session)
    await db.flush()
    return session


async def _refusal(db, user_id: str, *, write: bool = False) -> int:
    with pytest.raises(HTTPException) as refused:
        await require_session_access(db, session_id="s1", user_id=user_id, require_write=write)
    return refused.value.status_code


@pytest.mark.asyncio
async def test_an_observer_reads_and_a_contributor_writes(db):
    session = await _session(db)
    db.add_all([SessionCollaborator(session_id="s1", user_id="observer", role="observer", invited_by="owner"),
                SessionCollaborator(session_id="s1", user_id="writer", role="contributor", invited_by="owner")])
    await db.flush()

    assert await require_session_access(db, session_id="s1", user_id="owner", require_write=True) == (session, "owner")
    assert (await require_session_access(db, session_id="s1", user_id="observer"))[1] == "observer"
    assert await _refusal(db, "observer", write=True) == 403
    assert (await require_session_access(db, session_id="s1", user_id="writer", require_write=True))[1] == "contributor"
    assert await list_accessible_sessions(db, user_id="observer") == [(session, "observer")]


@pytest.mark.asyncio
async def test_a_stranger_learns_nothing_about_the_session(db):
    await _session(db)
    assert await _refusal(db, "stranger") == 404
    assert await get_session_access_role(db, session_id="s1", user_id="stranger") is None
    assert await list_accessible_sessions(db, user_id="stranger") == []


@pytest.mark.asyncio
async def test_a_read_grant_never_writes_and_an_expired_grant_opens_nothing(db):
    await _session(db)
    grant = SessionAccess(session_id="s1", user_id="guest", access_scope="read", granted_by="owner",
                          expires_at=utc_now() + timedelta(hours=1))
    db.add(grant)
    await db.flush()
    assert await get_session_access_role(db, session_id="s1", user_id="guest") == "read"
    assert await _refusal(db, "guest", write=True) == 403

    grant.expires_at = utc_now() - timedelta(seconds=1)
    await db.flush()
    assert await _refusal(db, "guest") == 404


@pytest.mark.asyncio
async def test_an_approval_resumes_exactly_the_turn_it_held_and_only_once(db):
    session = await _session(db)
    db.add(Message(id="m1", session_id="s1", role="user", content=" deploy it "))
    await db.flush()
    metadata = dict(session.metadata_)
    begin_chat_turn(metadata, user_message_id="m1", started_at=datetime(2026, 1, 1))
    session.metadata_ = metadata

    assert hold_turn_for_approval(session, approval_id="a1", requested_by="owner")
    after = dict(session.metadata_)
    end_chat_turn(after)
    session.metadata_ = after
    assert set(session.metadata_) == {PAUSED_TURNS_METADATA_KEY}
    assert not hold_turn_for_approval(session, approval_id="a2", requested_by="owner")

    assert await take_paused_turn(db, session, approval_id="a1") == PausedTurn("a1", "m1", "owner", "deploy it")
    assert await take_paused_turn(db, session, approval_id="a1") == TurnNotResumable("a1", "no_paused_turn")


@pytest.mark.asyncio
async def test_only_a_session_writer_decides_an_approval(db):
    await _session(db)
    approval = Approval(id="a1", session_id="s1")
    await require_approval_decision_access(db, approval=approval, user_id="owner")
    with pytest.raises(HTTPException) as refused:
        await require_approval_decision_access(db, approval=approval, user_id="stranger")
    assert refused.value.status_code == 404
