"""A cancellation that arrives while usage is written neither loses nor doubles the row, and still cancels."""

from __future__ import annotations

import asyncio
from collections.abc import Coroutine
from decimal import Decimal
from typing import Any

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.runtime import usage_session
from app.models import UsageEvent
from app.services.governed_agent_run.attempt_settlement import CallAttempts, settle_unanswered_attempts
from app.services.governed_agent_run.model_failover import alias_chains
from app.services.model_dispatch.turn import ModelTurn
from tests.conftest import _test_session_factory

from .test_governed_model_call_accounting import MESSAGES, USAGE, Wire, answer, governed, runtime
from .test_governed_usage_isolation import caller, context  # noqa: F401 - fixtures

pytestmark = pytest.mark.committed_db

WAIT_LIMIT_SECONDS = 15


# Holds the first ledger write at one point, and counts the sessions left open.
class Commits:
    def __init__(self) -> None:
        self.hold_at = "before-commit"
        self.failure: Exception | None = None
        self.reached = asyncio.Event()
        self.release = asyncio.Event()
        self.open_sessions = 0

    async def hold(self, point: str) -> None:
        if point != self.hold_at or self.reached.is_set():
            return
        self.reached.set()
        await self.release.wait()
        if self.failure is not None:
            raise self.failure


@pytest.fixture
def commits(monkeypatch) -> Commits:
    state = Commits()

    class HeldSession(AsyncSession):
        async def __aenter__(self):
            state.open_sessions += 1
            return await super().__aenter__()

        async def __aexit__(self, *exc_info):
            await super().__aexit__(*exc_info)
            state.open_sessions -= 1

        async def flush(self, objects=None) -> None:
            await state.hold("flush")
            await super().flush(objects)

        async def commit(self) -> None:
            await state.hold("before-commit")
            await super().commit()
            await state.hold("after-commit")

    monkeypatch.setattr(usage_session, "AsyncSession", HeldSession)
    return state


async def cancel_during_commit(work: Coroutine[Any, Any, Any], commits: Commits, *, times: int = 1) -> None:
    async with asyncio.timeout(WAIT_LIMIT_SECONDS):
        task = asyncio.create_task(work)
        await commits.reached.wait()
        for _ in range(times):
            task.cancel()
            await asyncio.sleep(0)
            await asyncio.sleep(0)
        commits.release.set()
        with pytest.raises(asyncio.CancelledError):
            await task
    assert task.cancelled()


async def rows(context) -> dict[str, tuple[Decimal, str]]:  # noqa: F811
    async with _test_session_factory() as reader:
        found = await reader.scalars(select(UsageEvent).where(UsageEvent.session_id == context.session_id))
        return {row.id: (row.cost, row.cost_status) for row in found}


KNOWN = (Decimal("0.25"), "gateway_reported_cost")
UNKNOWN = (Decimal("0"), "cost_unknown")


@pytest.mark.parametrize("times", [1, 3])
@pytest.mark.parametrize(
    ("outcome", "expected", "hold_at"),
    [
        pytest.param(outcome, expected, hold_at, id=f"{name}-{hold_at}")
        for name, outcome, expected, points in (
            ("served", answer, KNOWN, ("flush", "before-commit", "after-commit")),
            ("refused-with-usage", lambda: {"content": "", "tool_calls": None, "usage": dict(USAGE)}, KNOWN,
             ("flush", "before-commit", "after-commit")),
            # Unknown rows are flushed by the commit itself.
            ("unanswered", lambda: httpx.ReadTimeout("cut off"), UNKNOWN, ("before-commit", "after-commit")),
            ("already-cancelled", asyncio.CancelledError, UNKNOWN, ("before-commit", "after-commit")),
        )
        for hold_at in points
    ],
)
async def test_a_cancelled_write_keeps_exactly_one_row(caller, context, commits, outcome, expected,  # noqa: F811
                                                       times, hold_at):
    commits.hold_at = hold_at
    wire = Wire(outcome())
    call = governed(caller, context, wire, runtime("primary"))
    await cancel_during_commit(call(MESSAGES, None), commits, times=times)
    assert await rows(context) == {wire.attempt_ids[0]: expected}
    assert commits.open_sessions == 0
    assert call.cost_usd == expected[0]


async def test_a_write_that_fails_after_the_cancellation_still_cancels(caller, context, commits, caplog):  # noqa: F811
    commits.hold_at = "flush"
    commits.failure = SQLAlchemyError("ledger down")
    call = governed(caller, context, Wire(answer()), runtime("primary"))
    await cancel_during_commit(call(MESSAGES, None), commits)
    assert "database_write_failed_after_cancellation" in caplog.text
    assert await rows(context) == {}
    assert commits.open_sessions == 0


@pytest.mark.parametrize(("failure", "billed"), [(None, KNOWN), (SQLAlchemyError("ledger down"), UNKNOWN)],
                         ids=["billed", "billing-failed"])
async def test_a_cancelled_settlement_still_settles_every_attempt(caller, context, commits, failure,  # noqa: F811
                                                                  billed):
    commits.hold_at = "flush"
    commits.failure = failure
    turn = ModelTurn(deadline=0.0)
    attempts = CallAttempts(turn)
    turn.settlements.update({"billed": "served", "unknown": "unknown", "unsent": "not_served"})
    turn.attempt_id = "billed"
    attempts.billed_answer = {"attempt_id": "billed", "usage": dict(USAGE), "model": "primary",
                              "provider_name": "gateway-primary", "driver": "litellm_gateway"}
    call = governed(caller, context, Wire(), runtime("primary"))
    [chain] = alias_chains([runtime("primary")])
    await cancel_during_commit(
        settle_unanswered_attempts(caller, attempts, account_refused=call._account_refused, context=context,
                                   chain=chain, dispatch_owner="work_item_analysis"), commits)
    assert await rows(context) == {"billed": billed, "unknown": UNKNOWN}
    assert commits.open_sessions == 0
