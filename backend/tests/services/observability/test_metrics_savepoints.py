"""Counts follow real savepoints (app/metrics/hook.py): only what the outermost commit stores is counted, once."""

from __future__ import annotations

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.metrics import agent_series
from app.metrics.hook import on_commit
from app.models.runtime.workflow_run import WorkflowRun
from app.services.observability import agent_metrics


@pytest.fixture(autouse=True)
def _empty_metrics():
    agent_metrics.reset()
    yield
    agent_metrics.reset()


def _with_real_savepoints(engine):
    # The SQLite driver begins too late for SAVEPOINT on its own: SQLAlchemy emits BEGIN itself.

    @event.listens_for(engine, "connect")
    def _no_driver_begin(connection, _record):
        connection.isolation_level = None

    @event.listens_for(engine, "begin")
    def _begin(connection):
        connection.exec_driver_sql("BEGIN")


@pytest.fixture
def engine():
    engine = create_engine("sqlite://", poolclass=StaticPool)
    _with_real_savepoints(engine)
    WorkflowRun.metadata.create_all(engine, tables=[WorkflowRun.__table__])
    yield engine
    engine.dispose()


@pytest.fixture
def session(engine):
    with Session(engine) as session:
        yield session


def _add(session, name: str) -> None:
    session.add(WorkflowRun(id=name, workflow_kind="phased", workflow_key=name, title="t", requested_by="u1"))


def _counted() -> dict[str, float]:
    return {key[0]: value for key, value in agent_series.RUNS_STARTED.series.items()}


def _stored(engine) -> dict[str, float]:
    with engine.connect() as connection:
        return {row[0]: 1 for row in connection.exec_driver_sql("SELECT id FROM workflow_runs")}


def _assert_counted_as_stored(engine, *names: str) -> None:
    assert _stored(engine) == dict.fromkeys(names, 1)
    assert _counted() == dict.fromkeys(names, 1)


def test_a_released_savepoint_counts_nothing_when_the_outer_transaction_rolls_back(engine, session):
    _add(session, "outer")
    session.flush()
    with session.begin_nested():
        _add(session, "inner")
        session.flush()
    assert _counted() == {}
    session.rollback()
    _assert_counted_as_stored(engine)
    _add(session, "next")
    session.commit()
    _assert_counted_as_stored(engine, "next")


def test_a_released_savepoint_counts_once_at_the_outer_commit(engine, session):
    _add(session, "outer")
    with session.begin_nested():
        _add(session, "inner")  # flushed by the release itself
    assert _counted() == {}
    session.commit()
    _assert_counted_as_stored(engine, "outer", "inner")
    session.commit()
    _assert_counted_as_stored(engine, "outer", "inner")


def test_a_rolled_back_savepoint_drops_only_its_own_counts(engine, session):
    _add(session, "before")
    session.flush()
    savepoint = session.begin_nested()
    _add(session, "ghost")
    session.flush()
    savepoint.rollback()
    _add(session, "after")
    session.commit()
    _assert_counted_as_stored(engine, "before", "after")


@pytest.mark.parametrize(("middle", "inner", "kept"), [
    ("commit", "commit", ("outer", "middle", "inner", "late")),
    ("commit", "rollback", ("outer", "middle", "late")),
    ("rollback", "commit", ("outer",)),
    ("rollback", "rollback", ("outer",)),
])
def test_deeper_savepoints_merge_into_the_one_around_them(engine, session, middle, inner, kept):
    _add(session, "outer")
    middle_savepoint = session.begin_nested()
    _add(session, "middle")
    inner_savepoint = session.begin_nested()
    _add(session, "inner")
    session.flush()
    getattr(inner_savepoint, inner)()
    _add(session, "late")
    session.flush()
    getattr(middle_savepoint, middle)()
    assert _counted() == {}
    session.commit()
    _assert_counted_as_stored(engine, *kept)


@pytest.mark.parametrize(("end", "kept"), [("commit", ("outer", "middle", "inner")), ("rollback", ("outer",))])
def test_ending_a_savepoint_ends_the_open_ones_inside_it(engine, session, end, kept):
    _add(session, "outer")
    middle = session.begin_nested()
    _add(session, "middle")
    session.begin_nested()
    _add(session, "inner")
    session.flush()
    getattr(middle, end)()
    assert _counted() == {}
    session.commit()
    _assert_counted_as_stored(engine, *kept)


def test_the_outer_commit_releases_open_savepoints_and_closing_the_session_drops_them(engine, session):
    session.begin_nested()
    _add(session, "released")
    session.commit()
    _assert_counted_as_stored(engine, "released")
    session.begin_nested()
    _add(session, "closed")
    session.flush()
    session.close()
    session.commit()
    _assert_counted_as_stored(engine, "released")


def test_a_failed_flush_in_a_savepoint_leaves_the_outer_counts(engine, session):
    _add(session, "outer")
    with pytest.raises(IntegrityError), session.begin_nested():
        _add(session, "ghost")
        session.flush()
        session.connection().exec_driver_sql("INSERT INTO workflow_runs (id) VALUES ('ghost')")
    session.commit()
    _assert_counted_as_stored(engine, "outer")


def test_on_commit_belongs_to_the_savepoint_it_is_called_in_and_keeps_the_order(session):
    seen: list[str] = []
    session.begin()
    on_commit(session, lambda: seen.append("first"))
    with session.begin_nested():
        on_commit(session, lambda: seen.append("second"))
    savepoint = session.begin_nested()
    on_commit(session, lambda: seen.append("ghost"))
    savepoint.rollback()
    on_commit(session, lambda: 1 / 0)  # a broken count stops no other
    on_commit(session, lambda: seen.append("third"))
    assert seen == []
    session.commit()
    assert seen == ["first", "second", "third"]


def test_on_commit_without_a_transaction_waits_for_the_next_outer_one_and_begins_none(session):
    seen: list[str] = []
    on_commit(session, lambda: seen.append("kept"))
    assert not session.in_transaction()
    with session.begin_nested():
        pass
    session.begin_nested().rollback()
    assert seen == []
    session.commit()
    assert seen == ["kept"]

    on_commit(session, lambda: seen.append("dropped"))
    session.begin()
    session.rollback()
    session.commit()
    assert seen == ["kept"]


@pytest.mark.asyncio
async def test_an_async_session_counts_the_same_way():
    engine = create_async_engine("sqlite+aiosqlite://", poolclass=StaticPool)
    _with_real_savepoints(engine.sync_engine)
    seen: list[str] = []
    try:
        async with engine.begin() as connection:
            await connection.run_sync(WorkflowRun.metadata.create_all, tables=[WorkflowRun.__table__])
        async with AsyncSession(engine) as db:
            on_commit(db, lambda: seen.append("waiting"))
            assert not db.in_transaction()
            async with db.begin_nested():
                _add(db, "released")
                on_commit(db, lambda: seen.append("released"))
            savepoint = await db.begin_nested()
            _add(db, "ghost")
            await db.flush()
            on_commit(db, lambda: seen.append("ghost"))
            await savepoint.rollback()
            assert (_counted(), seen) == ({}, [])
            await db.commit()
            assert (_counted(), seen) == ({"released": 1}, ["waiting", "released"])

            async with db.begin_nested():
                _add(db, "undone")
                on_commit(db, lambda: seen.append("undone"))
            await db.rollback()
            await db.commit()
        assert (_counted(), seen) == ({"released": 1}, ["waiting", "released"])
    finally:
        await engine.dispose()
