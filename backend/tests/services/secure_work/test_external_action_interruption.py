"""An interrupted tracker write keeps the evidence it already has and never blocks an item without need."""

import asyncio

import pytest
from fastapi import HTTPException
from sqlalchemy import event, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.core import independent_write_engine
from app.models import User, WorkExternalAction, WorkItem
from app.services.operations import emergency_stop
from app.services.secure_work.action_reconciliation import reconcile_action
from app.services.secure_work.action_transport import checkpoint, release_before_io, send_effect
from tests.services.secure_work.test_tracker_recovery import _job


class _Response:
    status_code = 201


def _comment_driver(sent, after=None):
    async def send():
        sent.append("comment")
        return _Response()

    async def driver(own, **kwargs):
        await release_before_io(own)
        await send_effect(own, "comment", send)
        if after is not None:
            return await after(own)
        return {"executed": True, "comment_posted": True}

    return driver


def _hold_commit(monkeypatch, matches):
    # Pause the first commit whose pending action matches, so a cancellation lands exactly there.
    entered, original = asyncio.Event(), AsyncSession.commit

    async def commit(self):
        rows = [row for row in (*self.new, *self.dirty) if isinstance(row, WorkExternalAction)]
        if not entered.is_set() and any(matches(row) for row in rows):
            entered.set()
            await asyncio.sleep(0.05)
        await original(self)

    monkeypatch.setattr(AsyncSession, "commit", commit)
    return entered


async def _cancel_at(apply, entered):
    task = asyncio.create_task(apply())
    await asyncio.wait_for(entered.wait(), 10)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task


async def _action(db):
    return await db.scalar(select(WorkExternalAction).execution_options(populate_existing=True))


async def test_cancellation_while_storing_the_acknowledgement_keeps_it(db, monkeypatch):
    sent = []
    apply = await _job(db, monkeypatch, _comment_driver(sent))
    entered = _hold_commit(monkeypatch, lambda row: row.receipt.get("steps") == {"comment": "accepted"})
    await _cancel_at(apply, entered)
    action = await _action(db)
    assert action.state == "uncertain" and action.receipt["steps"] == {"comment": "accepted"}
    admin = await db.scalar(select(User).where(User.username == "admin"))
    with pytest.raises(HTTPException) as refused:
        await reconcile_action(db, user=admin, item_id=action.work_item_id, action_id=action.id,
                               payload={"outcome": "not_applied", "verified_at_source": True})
    assert refused.value.detail["code"] == "external_action_already_applied"
    assert sent == ["comment"]


@pytest.mark.parametrize("held", [False, True])
async def test_cancellation_while_storing_the_result_is_replayed_without_a_second_write(client, db, monkeypatch, held):
    sent = []
    apply = await _job(db, monkeypatch, _comment_driver(sent))
    await _cancel_at(apply, _hold_commit(monkeypatch, lambda row: row.state == "delivered"))
    assert (await _action(db)).state == "delivered"
    if held:
        admin = await db.scalar(select(User).where(User.username == "admin"))
        await emergency_stop.stop(db, admin, None, "stop")
        assert await emergency_stop.new_starts_held(db, None)
    await apply()
    await db.commit()
    assert (await _action(db)).state == "completed"
    assert sent == ["comment"]


async def test_cancellation_while_reserving_frees_the_item(db, monkeypatch):
    sent = []
    apply = await _job(db, monkeypatch, _comment_driver(sent))
    await _cancel_at(apply, _hold_commit(monkeypatch, lambda row: row.state == "dispatching" and "steps" not in row.receipt))
    action = await _action(db)
    assert action.state == "not_sent" and action.active_item_id is None and sent == []
    await apply()
    assert sent == ["comment"]


async def test_repeated_cancellation_still_records_the_uncertain_write(db, monkeypatch):
    sending = asyncio.Event()

    async def hang(own):
        sending.set()
        await asyncio.Event().wait()

    apply = await _job(db, monkeypatch, _comment_driver([], hang))
    entered = _hold_commit(monkeypatch, lambda row: row.state == "uncertain")
    task = asyncio.create_task(apply())
    await asyncio.wait_for(sending.wait(), 10)
    task.cancel()
    await asyncio.wait_for(entered.wait(), 10)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert (await _action(db)).state == "uncertain"


async def test_cancellation_is_not_replaced_when_the_action_was_closed_meanwhile(db, monkeypatch):
    sending = asyncio.Event()

    async def closed_meanwhile(own):
        await own.execute(update(WorkExternalAction).values(state="completed", active_item_id=None))
        await own.commit()
        sending.set()
        await asyncio.Event().wait()

    apply = await _job(db, monkeypatch, _comment_driver([], closed_meanwhile))
    await _cancel_at(apply, sending)
    assert (await _action(db)).state == "completed"


async def test_unexpected_failure_after_a_write_is_open_for_reconciliation_at_once(db, monkeypatch):
    async def malformed(own):
        raise ValueError("malformed answer")

    apply = await _job(db, monkeypatch, _comment_driver([], malformed))
    with pytest.raises(ValueError, match="malformed answer"):
        await apply()
    action = await _action(db)
    assert action.state == "uncertain" and action.active_item_id == action.work_item_id


async def test_a_started_write_reported_as_not_executed_keeps_the_slot(db, monkeypatch):
    sent = []

    async def not_executed(own):
        return {"executed": False}

    apply = await _job(db, monkeypatch, _comment_driver(sent, not_executed))
    for _ in range(2):
        with pytest.raises(HTTPException) as pending:
            await apply()
        assert pending.value.detail["code"] == "external_action_uncertain"
    item = await db.scalar(select(WorkItem).where(WorkItem.source_key == "T-1"))
    assert item.work_state == "intake" and sent == ["comment"]


async def test_the_outcome_is_recorded_under_the_row_lock(db, monkeypatch):
    # SQLite ignores FOR UPDATE; PostgreSQL needs it so an operator's decision is never overwritten.
    locked = []

    async def driver(own, **kwargs):
        event.listen(own.sync_session, "do_orm_execute",
                     lambda state: locked.append(state.statement._for_update_arg is not None))
        return {"executed": True}

    apply = await _job(db, monkeypatch, driver)
    await apply()
    assert locked == [True]


@pytest.mark.committed_db
async def test_no_connection_is_held_while_sending_or_after_cancellation(db, monkeypatch):
    sending, held = asyncio.Event(), []

    async def send():
        sending.set()
        await asyncio.Event().wait()

    async def driver(own, **kwargs):
        await own.scalar(select(WorkItem.id))
        await release_before_io(own)
        await checkpoint(own, "labels")
        await checkpoint(own, "labels", 204)
        await send_effect(own, "comment", send)

    apply = await _job(db, monkeypatch, driver)
    for engine in {db.bind.sync_engine, independent_write_engine(db.bind).sync_engine}:
        event.listen(engine, "checkout", lambda connection, *_: held.append(connection))
        event.listen(engine, "checkin", lambda connection, *_: held.remove(connection))
    task = asyncio.create_task(apply())
    await asyncio.wait_for(sending.wait(), 10)
    assert held == []
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert held == []
    assert (await _action(db)).receipt["steps"] == {"labels": "accepted", "comment": "sending"}
