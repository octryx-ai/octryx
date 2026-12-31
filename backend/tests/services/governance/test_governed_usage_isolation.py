"""A governed model call keeps its usage without committing, or losing, the work its caller has not committed yet."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Callable
from typing import Any

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import AsyncAdaptedQueuePool

from app.db.core import configure_sqlite_connections, independent_write_engine
from app.models import BudgetAlert, BudgetPolicy, Project, Session, UsageEvent
from app.services.governed_agent_run.context import ExecutionContext
from app.services.governed_agent_run.refusals import RunRefusal
from tests.conftest import _test_engine, _test_session_factory
from tests.knowledge_evidence_seed_support import seed_member, seed_workspace
from tests.services.governance.test_governed_model_call_accounting import MESSAGES, Wire, answer, governed, runtime

pytestmark = pytest.mark.committed_db

PENDING = "pending caller work"
# A second connection that waits for the caller's SQLite write lock would wait for the whole busy timeout.
LOCK_WAIT_LIMIT_SECONDS = 15

OUTCOMES = pytest.mark.parametrize(
    ("outcome", "raised"),
    [
        (answer, None),
        (lambda: httpx.ReadTimeout("cut off"), RunRefusal),
        (asyncio.CancelledError, asyncio.CancelledError),
    ],
    ids=["served", "unanswered", "cancelled"],
)


@pytest.fixture
async def context(db) -> ExecutionContext:
    workspace_id = await seed_workspace(db)
    user_id = await seed_member(db, workspace_id=workspace_id, role="owner")
    session = Session(user_id=user_id, project_id=workspace_id, agent_type="work_item_analysis", status="active")
    db.add(session)
    await db.commit()
    return ExecutionContext(run_id="run", attempt_id="run", session_id=session.id, workspace_id=workspace_id,
                            user_id=user_id)


@pytest.fixture
async def caller(context) -> AsyncIterator[AsyncSession]:
    async with _test_session_factory() as session:
        yield session


async def pending_update(caller: AsyncSession, context: ExecutionContext) -> Project:
    project = await caller.get(Project, context.workspace_id)
    project.description = PENDING
    return project


async def call_model(caller: AsyncSession, context: ExecutionContext, outcome: Callable[[], Any],
                     raised: type[BaseException] | None) -> str:
    wire = Wire(outcome())
    call = governed(caller, context, wire, runtime("primary"))
    async with asyncio.timeout(LOCK_WAIT_LIMIT_SECONDS):
        if raised is None:
            await call(MESSAGES, None)
        else:
            with pytest.raises(raised):
                await call(MESSAGES, None)
    [attempt_id] = wire.attempt_ids
    return attempt_id


async def committed(context: ExecutionContext) -> tuple[str | None, list[str]]:
    async with _test_session_factory() as reader:
        description = await reader.scalar(select(Project.description).where(Project.id == context.workspace_id))
        usage = await reader.scalars(select(UsageEvent.id).where(UsageEvent.session_id == context.session_id))
        return description, list(usage)


@OUTCOMES
async def test_a_pending_update_stays_the_callers_while_the_usage_is_durable(caller, context, outcome, raised):
    project = await pending_update(caller, context)
    attempt_id = await call_model(caller, context, outcome, raised)
    assert project.description == PENDING
    assert await committed(context) == (None, [attempt_id])
    await caller.rollback()
    await caller.refresh(project)
    assert project.description is None
    assert await committed(context) == (None, [attempt_id])


async def test_a_budget_check_does_not_commit_the_callers_pending_update(db, caller, context):
    db.add(BudgetPolicy(name="workspace", project_id=context.workspace_id, daily_request_limit=1000))
    await db.commit()
    await pending_update(caller, context)
    attempt_id = await call_model(caller, context, answer, None)
    await caller.rollback()
    assert await committed(context) == (None, [attempt_id])


async def test_a_budget_refusal_keeps_its_alert_without_the_callers_pending_update(db, caller, context):
    db.add(BudgetPolicy(name="workspace", project_id=context.workspace_id, daily_request_limit=1))
    await db.commit()
    await pending_update(caller, context)
    wire = Wire(answer())
    with pytest.raises(RunRefusal, match="budget_limit_exceeded"):
        await governed(caller, context, wire, runtime("primary"))(MESSAGES, None)
    await caller.rollback()
    assert wire.attempt_ids == []
    assert await committed(context) == (None, [])
    async with _test_session_factory() as reader:
        alerts = await reader.scalars(select(BudgetAlert.threshold_level)
                                      .where(BudgetAlert.project_id == context.workspace_id))
        assert list(alerts) == ["block"]


async def test_no_database_connection_is_held_while_the_provider_answers(context):
    engine = create_async_engine(_test_engine.url, connect_args={"timeout": 60}, poolclass=AsyncAdaptedQueuePool,
                                 pool_size=1, max_overflow=0, pool_timeout=0.5)
    configure_sqlite_connections(engine)
    held: list[tuple[int, int]] = []

    class WatchedWire(Wire):
        async def chat(self, **kwargs: Any) -> dict[str, Any]:
            held.append((engine.pool.checkedout(), independent_write_engine(engine).pool.checkedout()))
            return await super().chat(**kwargs)

    try:
        async with AsyncSession(engine) as session:
            wire = WatchedWire(answer())
            await governed(session, context, wire, runtime("primary"))(MESSAGES, None)
    finally:
        await independent_write_engine(engine).dispose()
        await engine.dispose()
    assert held == [(0, 0)]
    assert await committed(context) == (None, wire.attempt_ids)


@OUTCOMES
async def test_a_flushed_update_is_not_committed_by_the_call(caller, context, outcome, raised):
    # The caller holds SQLite's only write lock, so its usage row cannot be durable before the caller commits.
    await pending_update(caller, context)
    await caller.flush()
    await call_model(caller, context, outcome, raised)
    await caller.rollback()
    assert (await committed(context))[0] is None


@OUTCOMES
async def test_a_flushed_update_and_the_usage_are_both_kept_when_the_caller_commits(caller, context, outcome, raised):
    await pending_update(caller, context)
    await caller.flush()
    attempt_id = await call_model(caller, context, outcome, raised)
    await caller.commit()
    assert await committed(context) == (PENDING, [attempt_id])
