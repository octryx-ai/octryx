"""Startup recovery decides on the stored turn owner, never on one this database session read earlier."""

from __future__ import annotations

import uuid
from datetime import timedelta

import pytest
from sqlalchemy import update

from app.models import ContextCheckpoint, Session
from app.models.runtime.process_lease import RuntimeProcessLease
from app.scheduler import TaskScheduler
from app.time_utils import utc_now


async def _session(db, owner: str | None, policy: str = "auto_retry") -> Session:
    row = Session(id=str(uuid.uuid4()), user_id="u1", agent_type="change", status="active", metadata_={},
                  run_status="in_progress", recovery_policy=policy, turn_owner_process_id=owner)
    db.add(row)
    await db.flush()
    db.add(ContextCheckpoint(id=str(uuid.uuid4()), session_id=row.id, checkpoint_name="turn", status="active"))
    return row


@pytest.mark.asyncio
async def test_recovery_rereads_an_owner_cached_before_the_takeover(db):
    now, live = utc_now(), str(uuid.uuid4())
    db.add(RuntimeProcessLease(id=live, started_at=now, heartbeat_at=now, expires_at=now + timedelta(minutes=5)))
    taken = await _session(db, str(uuid.uuid4()))
    abandoned = await _session(db, str(uuid.uuid4()))
    unowned = await _session(db, None)
    manual = await _session(db, str(uuid.uuid4()), policy="manual_resume")
    await db.commit()
    for row in (taken, abandoned, unowned, manual):
        await db.refresh(row)
    # The takeover reaches the table while this session still holds the previous owner in memory.
    await db.execute(update(Session).where(Session.id == taken.id).values(turn_owner_process_id=live)
                     .execution_options(synchronize_session=False))

    await TaskScheduler()._recover_interrupted_runs(db)

    for row in (taken, abandoned, unowned, manual):
        await db.refresh(row)
    assert (taken.run_status, taken.turn_owner_process_id) == ("in_progress", live)
    assert abandoned.run_status is None and unowned.run_status is None
    assert manual.run_status == "in_progress"


@pytest.mark.asyncio
async def test_recovery_only_changes_locked_sessions(db, monkeypatch):
    from app.scheduler.dispatch import registration

    locked = await _session(db, None)
    late = await _session(db, None)
    await db.commit()
    await db.refresh(locked)
    await db.refresh(late)

    async def locked_ids(_db):
        return [locked.id]

    monkeypatch.setattr(registration, "lock_interrupted_sessions", locked_ids)
    await TaskScheduler()._recover_interrupted_runs(db)
    await db.refresh(locked)
    await db.refresh(late)
    assert locked.run_status is None
    assert late.run_status == "in_progress"
