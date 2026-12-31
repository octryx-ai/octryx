"""Tests for double-texting guard and message idempotency."""

import logging
import uuid

import pytest

from app.models import Message, Session
from app.services.double_text_guard_service import DoubleTextGuardError, check_double_text_guard
from app.services.session.run_state import (
    RUN_STATUS_AWAITING_APPROVAL,
    RUN_STATUS_COMPLETED,
    RUN_STATUS_FAILED,
    RUN_STATUS_IN_PROGRESS,
    RUN_STATUS_STOPPED,
    set_session_run_state,
)


@pytest.mark.asyncio
async def test_double_text_guard_passes_when_not_running(db):
    session = Session(id=str(uuid.uuid4()), user_id="u1", agent_type="change", status="active", metadata_={})
    db.add(session)
    await db.commit()

    await check_double_text_guard(db, session)


@pytest.mark.asyncio
async def test_double_text_guard_raises_when_in_progress(db):
    session = Session(
        id=str(uuid.uuid4()),
        user_id="u1",
        agent_type="change",
        status="active",
        metadata_={},
        run_status=RUN_STATUS_IN_PROGRESS,
    )
    db.add(session)
    await db.commit()

    with pytest.raises(DoubleTextGuardError) as exc_info:
        await check_double_text_guard(db, session)
    assert exc_info.value.session_id == session.id
    assert exc_info.value.current_status == RUN_STATUS_IN_PROGRESS


@pytest.mark.asyncio
async def test_a_run_started_by_the_session_engine_is_refused_and_recorded_in_the_column(db):
    session = Session(id=str(uuid.uuid4()), user_id="u1", agent_type="change", status="active", metadata_={})
    set_session_run_state(session, RUN_STATUS_IN_PROGRESS)
    db.add(session)
    await db.commit()
    assert session.run_status is None

    with pytest.raises(DoubleTextGuardError) as exc_info:
        await check_double_text_guard(db, session)
    assert exc_info.value.current_status == RUN_STATUS_IN_PROGRESS
    await db.refresh(session)  # reads the flushed row
    assert session.run_status == RUN_STATUS_IN_PROGRESS


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "ended_as", [RUN_STATUS_COMPLETED, RUN_STATUS_FAILED, RUN_STATUS_STOPPED, RUN_STATUS_AWAITING_APPROVAL]
)
async def test_a_run_the_session_engine_ended_or_paused_admits_the_next_turn(db, ended_as):
    session = Session(id=str(uuid.uuid4()), user_id="u1", agent_type="change", status="active", metadata_={})
    set_session_run_state(session, RUN_STATUS_IN_PROGRESS)
    set_session_run_state(session, ended_as)
    db.add(session)
    await db.commit()

    await check_double_text_guard(db, session)
    assert session.run_status is None


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("column_status", "warns"),
    [("completed", False), ("error", False), ("stopped", False), ("cancelled", False), ("unexpected", True)],
)
async def test_a_column_status_that_is_not_running_admits_the_turn(db, caplog, column_status, warns):
    session = Session(id=str(uuid.uuid4()), user_id="u1", agent_type="change", status="active", metadata_={},
                      run_status=column_status)
    db.add(session)
    await db.commit()

    with caplog.at_level(logging.WARNING, logger="app.services.double_text_guard_service"):
        await check_double_text_guard(db, session)
    assert session.run_status == column_status
    assert ("proceeding with caution" in caplog.text) is warns


@pytest.mark.asyncio
async def test_idempotency_key_on_message(db):
    session_id = str(uuid.uuid4())
    session = Session(id=session_id, user_id="u1", agent_type="change", status="active", metadata_={})
    db.add(session)
    await db.commit()

    key = str(uuid.uuid4())
    msg = Message(
        id=str(uuid.uuid4()),
        session_id=session_id,
        role="user",
        content="Hello world",
        idempotency_key=key,
    )
    db.add(msg)
    await db.commit()

    fetched = await db.get(Message, msg.id)
    assert fetched is not None
    assert fetched.idempotency_key == key


@pytest.mark.asyncio
async def test_double_text_guard_with_completed_session(db):
    session = Session(
        id=str(uuid.uuid4()),
        user_id="u1",
        agent_type="change",
        status="completed",
        metadata_={},
        run_status="completed",
    )
    db.add(session)
    await db.commit()

    # Should not raise — completed is a terminal state
    await check_double_text_guard(db, session)


@pytest.mark.asyncio
async def test_double_text_guard_syncs_metadata_to_db(db):
    session = Session(
        id=str(uuid.uuid4()),
        user_id="u1",
        agent_type="change",
        status="active",
        metadata_={"run_status": RUN_STATUS_IN_PROGRESS},
        run_status=None,
    )
    db.add(session)
    await db.commit()

    with pytest.raises(DoubleTextGuardError):
        await check_double_text_guard(db, session)
