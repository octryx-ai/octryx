"""Trigger events and savepoints: a burst counts the whole transaction, a rolled back savepoint leaves nothing behind."""

from __future__ import annotations

import pytest
import pytest_asyncio
from sqlalchemy import event, select

from app.models import Project, TriggerEvent, WorkItem
from app.models.runtime import trigger_outbox
from app.models.runtime.trigger_outbox import (
    BULK_THRESHOLD,
    emit_event,
    register_row_events,
    unregister_row_events,
)
from app.services.secure_work.workspace_immutable import insert_source_item

BURST = BULK_THRESHOLD + 1


@pytest.fixture
def woken():
    calls = []

    def waker():
        calls.append(True)

    trigger_outbox.on_commit(waker)
    yield calls
    trigger_outbox._WAKERS.remove(waker)


@pytest_asyncio.fixture
async def workspace_id(db):
    found = (await db.execute(select(Project.id).where(Project.name == "acme-orders"))).scalar_one()
    await db.commit()
    return found


def _item(workspace_id: str, key: str) -> WorkItem:
    return WorkItem(project_id=workspace_id, source_type="jira", source_instance="default", source_key=key, title=key)


async def _insert(db, workspace_id: str, prefix: str, count: int) -> None:
    for index in range(count):
        await insert_source_item(db, _item(workspace_id, f"{prefix}-{index}"))


async def _flags(db) -> list[bool]:
    return list((await db.execute(select(TriggerEvent.bulk).where(TriggerEvent.type == "work_item.created"))).scalars())


@pytest.mark.asyncio
@pytest.mark.parametrize(("count", "bulk"), [(BULK_THRESHOLD, False), (BURST, True)])
async def test_items_inserted_in_a_savepoint_each_count_as_one_import(db, workspace_id, woken, count, bulk):
    await _insert(db, workspace_id, "OPS", count)
    assert woken == []
    await db.commit()
    assert await _flags(db) == [bulk] * count
    assert woken == [True]


@pytest.mark.asyncio
async def test_rolled_back_savepoints_do_not_make_a_real_event_a_burst(db, workspace_id, woken):
    for index in range(BULK_THRESHOLD):
        savepoint = await db.begin_nested()
        db.add(_item(workspace_id, f"LOST-{index}"))
        await db.flush()
        await savepoint.rollback()
    await insert_source_item(db, _item(workspace_id, "OPS-1"))
    await db.commit()
    assert await _flags(db) == [False]
    assert woken == [True]


@pytest.mark.asyncio
async def test_a_savepoint_rollback_keeps_what_the_outer_transaction_wrote(db, workspace_id, woken):
    await _insert(db, workspace_id, "OPS", BULK_THRESHOLD)
    savepoint = await db.begin_nested()
    db.add(_item(workspace_id, "LOST"))
    await db.flush()
    await savepoint.rollback()
    db.add(_item(workspace_id, "LAST"))  # only the outer commit flushes it
    await db.commit()
    assert await _flags(db) == [True] * BURST
    assert woken == [True]


@pytest.mark.asyncio
async def test_a_rolled_back_level_drops_the_savepoints_released_into_it(db, workspace_id, woken):
    outer = await db.begin_nested()
    await _insert(db, workspace_id, "LOST", BULK_THRESHOLD)
    await outer.rollback()
    db.add(_item(workspace_id, "OPS-1"))
    await db.commit()
    assert await _flags(db) == [False]
    assert woken == [True]


@pytest.mark.asyncio
async def test_events_of_every_released_level_count_together(db, workspace_id, woken):
    db.add(_item(workspace_id, "ROOT"))
    async with db.begin_nested():
        db.add(_item(workspace_id, "MIDDLE"))
        async with db.begin_nested():
            await _insert(db, workspace_id, "INNER", BURST - 3)
        db.add(_item(workspace_id, "RELEASE"))  # only the savepoint's release flushes it
    await db.commit()
    assert await _flags(db) == [True] * BURST
    assert woken == [True]


@pytest.mark.asyncio
@pytest.mark.parametrize("direct", [True, False])
async def test_a_commit_with_only_rolled_back_events_wakes_nobody(db, workspace_id, woken, direct):
    savepoint = await db.begin_nested()
    if direct:
        assert await emit_event(db, workspace_id=workspace_id, type="test.changed", dedupe_key="lost")
    else:
        db.add(_item(workspace_id, "LOST"))
        await db.flush()
    await savepoint.rollback()
    await db.commit()
    assert woken == []


@pytest.mark.asyncio
@pytest.mark.parametrize("nested", [True, False])
async def test_a_directly_emitted_event_wakes_once_at_the_outer_commit(db, workspace_id, woken, nested):
    if nested:
        async with db.begin_nested():
            await emit_event(db, workspace_id=workspace_id, type="test.changed", dedupe_key="kept")
    else:
        await emit_event(db, workspace_id=workspace_id, type="test.changed", dedupe_key="kept")
        await (await db.begin_nested()).rollback()
    assert woken == []
    await db.commit()
    assert woken == [True]
    await db.execute(select(Project.id).limit(1))
    await db.commit()
    assert woken == [True]


@pytest.mark.asyncio
@pytest.mark.parametrize("end", ["rollback", "close"])
async def test_an_abandoned_transaction_leaves_nothing_for_the_next_one(db, workspace_id, woken, end):
    await _insert(db, workspace_id, "LOST", BULK_THRESHOLD)
    await getattr(db, end)()
    await db.execute(select(Project.id).limit(1))
    await db.commit()
    assert woken == []
    db.add(_item(workspace_id, "OPS-1"))
    await db.commit()
    assert await _flags(db) == [False]
    assert woken == [True]


@pytest.fixture
def project_events():
    keys: list[str] = []

    def collect(_session, row, new):
        return [] if new else [{"workspace_id": row.id, "type": "test.changed", "dedupe_key": key} for key in keys]

    register_row_events(Project, collect)
    yield keys
    unregister_row_events(Project, collect)


@pytest.mark.asyncio
async def test_events_dropped_as_duplicates_neither_make_a_burst_nor_wake(db, workspace_id, woken, project_events):
    project = await db.get(Project, workspace_id)
    known = [f"known-{index}" for index in range(BULK_THRESHOLD)]
    project_events[:] = known
    project.description = "first"
    await db.commit()
    project_events[:] = [*known, "new"]
    project.description = "second"
    await db.commit()
    flags = (await db.execute(select(TriggerEvent.bulk).where(TriggerEvent.type == "test.changed"))).scalars().all()
    assert flags == [False] * BURST
    assert woken == [True, True]
    project.description = "third"
    await db.commit()
    assert woken == [True, True]


@pytest.fixture
def marks(db):
    seen = []

    def record(_connection, _cursor, statement, *_rest):
        if statement.startswith("UPDATE trigger_events"):
            seen.append(statement)

    engine = db.get_bind()
    event.listen(engine, "before_cursor_execute", record)
    yield seen
    event.remove(engine, "before_cursor_execute", record)


@pytest.mark.asyncio
@pytest.mark.parametrize("levels", [1, 2, 3])
@pytest.mark.parametrize(("count", "bulk"), [(BULK_THRESHOLD, False), (BURST, True)])
async def test_an_outer_commit_that_releases_open_savepoints_marks_once(
    db, workspace_id, woken, marks, levels, count, bulk,
):
    async with db.begin():
        await _insert(db, workspace_id, "ROOT", count - levels)
        for level in range(levels):
            await db.begin_nested()
            db.add(_item(workspace_id, f"OPEN-{level}"))  # the last one is flushed only by the outer commit
    assert await _flags(db) == [bulk] * count
    assert woken == [True]
    assert len(marks) == int(bulk)


@pytest.mark.asyncio
async def test_savepoints_released_with_an_open_one_inside_are_marked_once_at_the_end(db, workspace_id, woken, marks):
    for index in range(BURST):
        async with db.begin_nested():
            await db.begin_nested()
            db.add(_item(workspace_id, f"OPS-{index}"))
    assert marks == []
    await db.commit()
    assert await _flags(db) == [True] * BURST
    assert woken == [True] and len(marks) == 1


@pytest.mark.asyncio
async def test_marks_made_in_a_savepoint_that_rolls_back_do_not_stay_on_the_outer_events(
    db, workspace_id, woken, marks,
):
    def refuse(_session):
        if marks:
            raise RuntimeError("commit refused")

    outer = await db.begin()
    await _insert(db, workspace_id, "ROOT", BULK_THRESHOLD)
    savepoint = await db.begin_nested()
    db.add(_item(workspace_id, "LOST"))
    event.listen(db.sync_session, "before_commit", refuse)
    try:
        with pytest.raises(RuntimeError, match="commit refused"):
            await outer.commit()
    finally:
        event.remove(db.sync_session, "before_commit", refuse)
    assert len(marks) == 1
    await savepoint.rollback()
    await db.commit()
    assert await _flags(db) == [False] * BULK_THRESHOLD
    assert woken == [True]
