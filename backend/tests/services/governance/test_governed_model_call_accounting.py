"""A governed model call authorizes what it sends and keeps one usage row per attempt that may have been charged."""

from __future__ import annotations

import asyncio
import uuid
from decimal import Decimal
from typing import Any

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.models import LLMModel, LLMProvider, Session, UsageEvent
from app.services.gateway_contract.errors import gateway_transport_error
from app.services.governed_agent_run import model_call as model_call_module
from app.services.governed_agent_run.context import ExecutionContext
from app.services.governed_agent_run.model_call import GovernedModelCall
from app.services.governed_agent_run.refusals import RunRefusal
from app.services.model_dispatch.turn import current_turn, model_turn
from tests.knowledge_evidence_seed_support import seed_member, seed_workspace

MESSAGES = [{"role": "user", "content": "hello"}]
# With tools an unreachable alias is not cycled again, so the next request goes to the next alias.
TOOLS = [{"type": "function", "function": {"name": "noop", "parameters": {}}}]
OUTPUT_PRICE = Decimal("10")
RUN_MAX_TOKENS = 1000
USAGE = {"prompt_tokens": 100, "completion_tokens": 50, "cost": 0.25, "cost_source": "gateway_reported"}


def answer(content: str = "served") -> dict[str, Any]:
    return {"content": content, "tool_calls": None, "usage": dict(USAGE)}


def runtime(alias: str, **overrides: Any) -> dict[str, Any]:
    return {"provider_name": f"gateway-{alias}", "driver": "litellm_gateway", "model": alias,
            "target_id": f"target-{alias}", "priority": 1, "max_runtime_retries": 0, "max_context_retries": 0,
            "max_malformed_retries": 0, **overrides}


# Scripted provider that reports to the turn what the gateway client reports for the same outcome.
class Wire:
    def __init__(self, *outcomes: Any) -> None:
        self.outcomes = list(outcomes)
        self.authorized: list[Decimal | None] = []
        self.sent_max_tokens: list[int] = []
        self.attempt_ids: list[str] = []

    def __call__(self, **_kwargs: Any) -> Wire:
        return self

    async def chat(self, *, max_tokens: int, **_kwargs: Any) -> dict[str, Any]:
        turn = current_turn()
        turn.before_send()
        self.authorized.append(turn.authorized_usd)
        self.sent_max_tokens.append(max_tokens)
        self.attempt_ids.append(turn.attempt_id)
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, httpx.ConnectError):
            turn.possible_charge = False
        if isinstance(outcome, httpx.TransportError):
            raise gateway_transport_error(outcome)
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome

    async def close(self) -> None:
        return None


@pytest.fixture
async def context(db) -> ExecutionContext:
    workspace_id = await seed_workspace(db)
    user_id = await seed_member(db, workspace_id=workspace_id, role="owner")
    session = Session(user_id=user_id, project_id=workspace_id, agent_type="work_item_analysis", status="active")
    db.add(session)
    await db.commit()
    return ExecutionContext(run_id="run", attempt_id="run", session_id=session.id, workspace_id=workspace_id,
                            user_id=user_id)


async def price(db, *aliases: str) -> None:
    for alias in aliases:
        provider = LLMProvider(id=str(uuid.uuid4()), name=f"gateway-{alias}", driver="litellm_gateway",
                               display_name=alias, is_active=True)
        db.add_all([provider, LLMModel(id=str(uuid.uuid4()), provider_id=provider.id, model_id=alias,
                                       pricing_input=0, pricing_output=OUTPUT_PRICE, is_active=True)])
    await db.commit()


def governed(db, context: ExecutionContext, wire: Wire, *runtimes: dict[str, Any]) -> GovernedModelCall:
    return GovernedModelCall(db, context, list(runtimes), get_provider=wire, max_tokens=RUN_MAX_TOKENS,
                             dispatch_owner="work_item_analysis")


# What survives when the caller's transaction is abandoned.
async def ledger(db, context: ExecutionContext) -> list[UsageEvent]:
    await db.rollback()
    rows = await db.scalars(select(UsageEvent).where(UsageEvent.session_id == context.session_id))
    return list(rows.all())


def output_cost(tokens: int) -> Decimal:
    return OUTPUT_PRICE * tokens / 1_000_000


@pytest.mark.parametrize("cap", [8000, 300, None])
async def test_the_authorized_cost_covers_the_output_cap_that_is_sent(db, context, cap):
    await price(db, "primary")
    wire = Wire(answer())
    await governed(db, context, wire, runtime("primary", max_tokens_per_request=cap))(MESSAGES, None)
    assert wire.sent_max_tokens == [cap or RUN_MAX_TOKENS]
    assert wire.authorized == [output_cost(cap or RUN_MAX_TOKENS)]


async def test_an_alias_change_is_authorized_at_the_next_aliass_own_cap(db, context):
    await price(db, "primary", "backup")
    wire = Wire(httpx.ConnectError("down"), answer())
    call = governed(db, context, wire, runtime("primary"), runtime("backup", max_tokens_per_request=8000))
    await call(MESSAGES, TOOLS)
    assert [fact["to_alias"] for fact in call.failovers] == ["backup"]
    assert wire.authorized == [output_cost(RUN_MAX_TOKENS), output_cost(8000)]
    # The refused connection was never served: only the answering attempt is accounted.
    [row] = await ledger(db, context)
    assert (row.id, row.model, row.cost) == (wire.attempt_ids[1], "backup", Decimal("0.25"))


async def test_an_alias_change_over_budget_sends_nothing_to_the_next_alias(db, context, monkeypatch):
    await price(db, "primary", "backup")
    checked = []
    enforce = model_call_module.enforce_budget_limits

    async def limited(*args, **kwargs):
        checked.append(kwargs["max_completion_tokens"])
        if kwargs["max_completion_tokens"] > 5000:
            raise model_call_module.BudgetLimitExceededError(
                policy_name="cap", metric_name="cost", projected_value=Decimal("1"), limit_value=Decimal("1"),
                threshold_level="block")
        return await enforce(*args, **kwargs)

    monkeypatch.setattr(model_call_module, "enforce_budget_limits", limited)
    wire = Wire(httpx.ConnectError("down"), answer())
    call = governed(db, context, wire, runtime("primary"), runtime("backup", max_tokens_per_request=8000))
    with pytest.raises(RunRefusal, match="budget_limit_exceeded"):
        await call(MESSAGES, TOOLS)
    assert checked == [RUN_MAX_TOKENS, 8000]
    assert len(wire.attempt_ids) == 1 and call.failovers == []
    assert await ledger(db, context) == []


@pytest.mark.parametrize(
    ("outcome", "raised"),
    [
        (asyncio.CancelledError(), asyncio.CancelledError),
        (httpx.ReadTimeout("cut off"), RunRefusal),
        ({"content": "", "tool_calls": None, "usage": {}}, RunRefusal),
    ],
    ids=["cancelled", "incomplete", "empty-without-usage"],
)
async def test_a_possibly_charged_attempt_without_an_answer_keeps_an_unpriced_row(db, context, outcome, raised):
    wire = Wire(outcome, answer())
    call = governed(db, context, wire, runtime("primary"), runtime("backup"))
    with pytest.raises(raised):
        await call(MESSAGES, None)
    assert len(wire.attempt_ids) == 1  # a possible charge is never bought twice
    [row] = await ledger(db, context)
    assert (row.id, row.provider, row.model) == (wire.attempt_ids[0], "gateway-primary", "primary")
    assert (row.cost, row.cost_status, row.dispatch_owner) == (Decimal("0"), "cost_unknown", "work_item_analysis")


async def test_served_usage_survives_a_later_cancelled_request(db, context):
    wire = Wire(answer(), asyncio.CancelledError())
    call = governed(db, context, wire, runtime("primary"))
    await call(MESSAGES, None)
    with pytest.raises(asyncio.CancelledError):
        await call(MESSAGES, None)
    rows = {row.id: row.cost for row in await ledger(db, context)}
    assert rows == {wire.attempt_ids[0]: Decimal("0.25"), wire.attempt_ids[1]: Decimal("0")}


async def test_a_failed_ledger_write_does_not_hide_the_cost_from_the_run(db, context, monkeypatch):
    async def broken(**_kwargs):
        raise SQLAlchemyError("ledger down")

    monkeypatch.setattr(model_call_module, "record_usage_event", broken)
    call = governed(db, context, Wire(answer()), runtime("primary"))
    with pytest.raises(SQLAlchemyError):
        await call(MESSAGES, None)
    assert (call.cost_usd, call.tokens_in, call.tokens_out) == (Decimal("0.25"), 100, 50)


async def test_a_refused_nested_call_leaves_the_owners_attempt_alone(db, context):
    with model_turn(5) as turn:
        turn.begin()
        turn.before_send()
        with pytest.raises(RunRefusal):
            await governed(db, context, Wire(answer()), runtime("primary"))(MESSAGES, None)
        assert turn.settlements == {}
    assert await ledger(db, context) == []
