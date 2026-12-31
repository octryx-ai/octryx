"""Phase durations (app/metrics/workflow_metrics.py) when one transaction passes several phases: each phase left is
counted once, for the time between the flushes that entered and left it, and only when the outermost commit stores it."""

from __future__ import annotations

from contextlib import nullcontext
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine, event, inspect
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.metrics import workflow_metrics
from app.models.runtime.workflow_run import WorkflowRun, WorkflowRunEvent
from app.services.observability import agent_metrics

RUN = "run-1"
WORKFLOW = "epic-delivery"


class _Clock:
    now = 1000.0

    def monotonic(self) -> float:
        return self.now


@pytest.fixture(autouse=True)
def _empty_metrics():
    agent_metrics.reset()
    yield
    agent_metrics.reset()


@pytest.fixture
def clock(monkeypatch):
    clock = _Clock()
    monkeypatch.setattr(workflow_metrics, "time", clock)
    return clock


@pytest.fixture
def session(clock):
    # A stored run that entered phase P at 1000.
    engine = create_engine("sqlite://", poolclass=StaticPool)

    # The SQLite driver begins too late for SAVEPOINT on its own: SQLAlchemy emits BEGIN itself.
    @event.listens_for(engine, "connect")
    def _no_driver_begin(connection, _record):
        connection.isolation_level = None

    @event.listens_for(engine, "begin")
    def _begin(connection):
        connection.exec_driver_sql("BEGIN")

    WorkflowRun.metadata.create_all(engine, tables=[WorkflowRun.__table__, WorkflowRunEvent.__table__])
    with Session(engine) as session:
        session.add(WorkflowRun(id=RUN, workflow_kind="phased", workflow_key=WORKFLOW, title="t", requested_by="u1",
                                status="running"))
        session.commit()
        _enter(session, clock, "P", at=1000)
        session.commit()
        yield session
    engine.dispose()


def _enter(session, clock, phase: str, *, at: float) -> None:
    clock.now = at
    session.add(WorkflowRunEvent(run_id=RUN, kind="node_entered", node_id=phase, detail={}))
    session.flush()


def _finish(session, clock, *, at: float) -> None:
    clock.now = at
    session.get(WorkflowRun, RUN).status = "completed"
    session.flush()


def _commit(session, clock, *, at: float = 9000) -> None:
    clock.now = at  # a late commit must not lengthen any phase
    session.commit()


def _durations() -> dict[tuple[str, str], tuple[int, float]]:
    # (phase, outcome) -> (count, sum of seconds).
    return {(phase, outcome): (counts[-1], total) for (workflow, phase, outcome), (counts, total)
            in workflow_metrics.PHASE_DURATION.series.items() if workflow == WORKFLOW}


ALL_LEFT = {("P", "next"): (1, 10.0), ("G", "next"): (1, 20.0), ("Q", "completed"): (1, 30.0)}


@pytest.mark.parametrize("nested", [(), ("G",), ("Q",), ("end",), ("G", "Q"), ("G", "Q", "end")])
def test_each_phase_passed_in_one_transaction_is_counted_once(session, clock, nested):
    def scope(step: str):
        return session.begin_nested() if step in nested else nullcontext()

    with scope("G"):
        _enter(session, clock, "G", at=1010)
    with scope("Q"):
        _enter(session, clock, "Q", at=1030)
    with scope("end"):
        _finish(session, clock, at=1060)
    assert _durations() == {}
    _commit(session, clock)
    assert _durations() == ALL_LEFT
    assert RUN not in workflow_metrics.PHASE_ENTERED
    session.commit()
    assert _durations() == ALL_LEFT


def test_one_savepoint_around_all_transitions_counts_the_same(session, clock):
    with session.begin_nested():
        _enter(session, clock, "G", at=1010)
        _enter(session, clock, "Q", at=1030)
        _finish(session, clock, at=1060)
    assert _durations() == {}
    _commit(session, clock)
    assert _durations() == ALL_LEFT


def test_an_outcome_phase_entered_and_finished_in_one_flush_is_the_one_that_completes(session, clock):
    clock.now = 1010
    session.get(WorkflowRun, RUN).status = "completed"
    session.add(WorkflowRunEvent(run_id=RUN, kind="node_entered", node_id="Q", detail={}))
    session.flush()
    _commit(session, clock)
    assert _durations() == {("P", "next"): (1, 10.0), ("Q", "completed"): (1, 0.0)}


def test_a_phase_first_entered_in_the_finishing_transaction_is_counted(session, clock):
    workflow_metrics.forget_run(RUN)  # as after a restart: this process never saw P
    _enter(session, clock, "G", at=1010)
    _enter(session, clock, "Q", at=1030)
    _finish(session, clock, at=1060)
    _commit(session, clock)
    assert _durations() == {("G", "next"): (1, 20.0), ("Q", "completed"): (1, 30.0)}


def test_a_run_whose_phase_is_unknown_counts_no_duration(session, clock):
    workflow_metrics.forget_run(RUN)
    _finish(session, clock, at=1060)
    _commit(session, clock)
    assert _durations() == {}


def test_a_rolled_back_transaction_leaves_the_stored_phase_running(session, clock):
    with session.begin_nested():
        _enter(session, clock, "G", at=1010)
    _enter(session, clock, "Q", at=1030)
    _finish(session, clock, at=1060)
    session.rollback()
    assert _durations() == {}
    assert workflow_metrics.PHASE_ENTERED[RUN] == ("P", 1000)
    _enter(session, clock, "Q", at=1100)
    _commit(session, clock)
    assert _durations() == {("P", "next"): (1, 100.0)}


def test_a_rolled_back_savepoint_leaves_no_ghost_phase(session, clock):
    savepoint = session.begin_nested()
    _enter(session, clock, "G", at=1010)
    savepoint.rollback()
    _enter(session, clock, "Q", at=1030)
    _finish(session, clock, at=1060)
    _commit(session, clock)
    assert _durations() == {("P", "next"): (1, 30.0), ("Q", "completed"): (1, 30.0)}


def _held(count) -> list[object]:
    # Everything a count keeps alive through its closures, nested counts included.
    found: list[object] = []
    waiting = [cell.cell_contents for cell in count.__closure__ or ()]
    while waiting:
        value = waiting.pop()
        found.append(value)
        if isinstance(value, list | tuple):
            waiting.extend(value)
        waiting.extend(cell.cell_contents for cell in getattr(value, "__closure__", None) or ())
    return found


def test_the_waiting_counts_hold_no_rows(session):
    run = session.get(WorkflowRun, RUN)
    entered = SimpleNamespace(run_id=RUN, node_id="G", kind="node_entered", detail={})
    for count in (workflow_metrics.run_event(None, entered), workflow_metrics.run_finished(run, "completed")):
        held = _held(count)
        assert RUN in held
        assert entered not in held
        assert not [value for value in held if inspect(value, raiseerr=False) is not None]
