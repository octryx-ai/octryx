"""The runs own their trigger events: a red check is written in any process, once, in the step's own flush."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from app.services import flow_budget
from app.services.flows import budget, trigger_chain, trigger_octryx
from app.services.workflow_run_contracts import compose_usage
from app.services.workflow_runs import run_events
from app.services.workflow_runs.sources import compose

BACKEND = Path(__file__).resolve().parents[2]

# A fresh process that never loads the app or the flows, and records a real gate as red.
FRESH = """
import asyncio
import sys
from types import SimpleNamespace

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.models import WorkflowRun
from app.models.runtime.trigger_outbox import registered_row_events
from app.orm.base import Base
from app.services.workflow_runs.gate_evaluation import _record_gate
from app.services.workflow_runs.graph import FAILED

GATE = SimpleNamespace(id="review_gate", title="Review gate")
FIRST = [("octryx.run.failed", "run-1"), ("octryx.check.red", "run-1")]


async def written(db):
    connection = await db.connection()
    rows = await connection.execute(text("select type, caused_by_run from trigger_events order by rowid"))
    return [tuple(row) for row in rows]


async def started(db, run_id):
    run = WorkflowRun(id=run_id, project_id="workspace-1", workflow_kind="phased", workflow_key="check",
                      title="Check", status="running", requested_by="user-1")
    db.add(run)
    await db.commit()
    return run


async def main():
    engine = create_async_engine("sqlite+aiosqlite://")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    async with AsyncSession(engine, expire_on_commit=False) as db:
        lost = await started(db, "run-0")
        assert registered_row_events(WorkflowRun) == [], "registered by an import"

        _record_gate(db, lost, GATE, "review", FAILED, [], [])
        await db.rollback()
        run = await started(db, "run-1")
        assert await written(db) == [], "a rolled back red was written"

        _record_gate(db, run, GATE, "review", FAILED, [], [])
        run.status = "failed"
        await db.flush()
        assert await written(db) == FIRST, await written(db)
        await db.commit()
        loaded = sorted(name for name in sys.modules if name.startswith("app.services.flows") or name == "app.main")
        assert loaded == [], loaded

        import app.services.flows.trigger_octryx

        assert len(registered_row_events(WorkflowRun)) == 1
        _record_gate(db, run, GATE, "review", FAILED, [], [])
        await db.commit()
        assert await written(db) == [*FIRST, ("octryx.check.red", "run-1")], await written(db)
    await engine.dispose()


asyncio.run(main())
"""


def test_a_fresh_process_without_the_flows_writes_the_red_check_and_the_runs_end_in_the_same_flush():
    done = subprocess.run([sys.executable, "-c", FRESH], cwd=BACKEND, capture_output=True, text=True, timeout=120,
                          check=False)
    assert done.returncode == 0, done.stderr


def test_the_flow_modules_share_the_runs_events_and_the_one_cost_check():
    for name in set(run_events.__all__) - {"WITHIN_RUN_KEY"}:
        assert getattr(trigger_octryx, name) is getattr(run_events, name)
    assert run_events.WITHIN_RUN_KEY == trigger_chain.AMBIENT_KEY
    for name in flow_budget.__all__:
        assert getattr(budget, name) is getattr(flow_budget, name)
    assert compose.budget_refusal is flow_budget.budget_refusal


def test_a_compose_calls_request_id_names_its_run_however_long_the_step():
    run_id = "0f8fad5b-d9cb-469f-a165-70867728950e"
    booked = compose_usage.usage_request_id(run_id, "step" * 40)
    assert len(booked) == compose_usage.REQUEST_ID_LENGTH and compose_usage.run_of_request(booked) == run_id
    assert [compose_usage.run_of_request(other) for other in (None, "", "compose:only")] == ["", "", ""]
