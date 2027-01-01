"""The cost preflight of a governed model call covers the tool definitions the call sends."""

from __future__ import annotations

import copy
import json
import uuid
from decimal import Decimal
from typing import Any

import httpx
import pytest

from app.models import BudgetPolicy, LLMModel, LLMProvider, Session
from app.services.gateway_contract.errors import gateway_transport_error
from app.services.governed_agent_run.context import ExecutionContext
from app.services.governed_agent_run.model_call import GovernedModelCall
from app.services.governed_agent_run.refusals import RunRefusal
from app.services.model_dispatch.turn import current_turn
from tests.knowledge_evidence_seed_support import seed_member, seed_workspace

MESSAGES = [{"role": "user", "content": "hello"}]
TOOLS = [{"type": "function", "function": {"name": "lookup", "description": "d" * 40_000, "parameters": {}}}]
UNSIZED_TOOLS = [{"type": "function", "function": {"name": "lookup", "parameters": {"enum": {"a", "b"}}}}]
# Priced per million tokens, so one estimated prompt token costs one dollar-millionth times this.
INPUT_PRICE = Decimal("100")
TOOLS_COST = INPUT_PRICE * (len(json.dumps(TOOLS)) // 4) / 1_000_000
REQUEST_CAP = "OCTRYX_AGENT_REQUEST_COST_LIMIT_USD"
SESSION_CAP = "OCTRYX_AGENT_SESSION_COST_LIMIT_USD"


class Wire:
    def __init__(self, *outcomes: Any) -> None:
        self.outcomes = list(outcomes)
        self.authorized: list[Decimal | None] = []
        self.sent: list[tuple[Any, Any]] = []

    def __call__(self, **_kwargs: Any) -> Wire:
        return self

    async def chat(self, *, messages: Any, tools: Any = None, **_kwargs: Any) -> dict[str, Any]:
        turn = current_turn()
        turn.before_send()
        self.authorized.append(turn.authorized_usd)
        self.sent.append((messages, tools))
        outcome = self.outcomes.pop(0) if self.outcomes else None
        if outcome is not None:
            turn.possible_charge = False
            raise gateway_transport_error(outcome)
        return {"content": "served", "tool_calls": None, "usage": {"prompt_tokens": 1, "completion_tokens": 1}}

    async def close(self) -> None:
        return None


@pytest.fixture
async def context(db, monkeypatch) -> ExecutionContext:
    monkeypatch.setenv(REQUEST_CAP, "0")
    monkeypatch.setenv(SESSION_CAP, "0")
    workspace_id = await seed_workspace(db)
    user_id = await seed_member(db, workspace_id=workspace_id, role="owner")
    session = Session(user_id=user_id, project_id=workspace_id, agent_type="work_item_analysis", status="active")
    db.add(session)
    for alias, price in (("free", Decimal("0")), ("priced", INPUT_PRICE)):
        provider = LLMProvider(id=str(uuid.uuid4()), name=f"gateway-{alias}", driver="litellm_gateway",
                               display_name=alias, is_active=True)
        db.add_all([provider, LLMModel(id=str(uuid.uuid4()), provider_id=provider.id, model_id=alias,
                                       pricing_input=price, pricing_output=0, is_active=True)])
    await db.commit()
    return ExecutionContext(run_id="run", attempt_id="run", session_id=session.id, workspace_id=workspace_id,
                            user_id=user_id)


def governed(db, context: ExecutionContext, wire: Wire, *aliases: str) -> GovernedModelCall:
    runtimes = [{"provider_name": f"gateway-{alias}", "driver": "litellm_gateway", "model": alias,
                 "target_id": f"target-{alias}", "priority": 1, "max_runtime_retries": 0, "max_context_retries": 0,
                 "max_malformed_retries": 0} for alias in aliases]
    return GovernedModelCall(db, context, runtimes, get_provider=wire, dispatch_owner="work_item_analysis")


async def add_policy(db, context: ExecutionContext, **limits: Any) -> None:
    db.add(BudgetPolicy(id=str(uuid.uuid4()), name="cap", project_id=context.workspace_id, is_active=True,
                        reset_period="daily", **limits))
    await db.commit()


async def test_the_first_call_authorizes_its_tools_and_sends_the_input_unchanged(db, context):
    wire = Wire()
    messages, tools = copy.deepcopy(MESSAGES), copy.deepcopy(TOOLS)
    await governed(db, context, wire, "priced")(messages, tools)
    assert wire.authorized[0] >= TOOLS_COST
    assert wire.sent == [(MESSAGES, TOOLS)]
    assert (messages, tools) == (MESSAGES, TOOLS)


@pytest.mark.parametrize("tools", [None, []])
async def test_a_call_without_tools_costs_only_its_messages(db, context, tools):
    wire = Wire()
    await governed(db, context, wire, "priced")(MESSAGES, tools)
    assert Decimal("0") < wire.authorized[0] < TOOLS_COST / 100


async def test_tools_over_the_request_cap_stop_the_first_call(db, context, monkeypatch):
    monkeypatch.setenv(REQUEST_CAP, str(TOOLS_COST / 2))
    wire = Wire()
    with pytest.raises(RunRefusal, match="budget_limit_exceeded"):
        await governed(db, context, wire, "priced")(MESSAGES, TOOLS)
    assert wire.sent == []


async def test_the_fallback_call_authorizes_its_tools(db, context):
    wire = Wire(httpx.ConnectError("down"))
    await governed(db, context, wire, "free", "priced")(MESSAGES, TOOLS)
    assert wire.authorized[0] == 0 and wire.authorized[1] >= TOOLS_COST
    assert wire.sent == [(MESSAGES, TOOLS)] * 2


async def test_tools_over_the_request_cap_stop_the_fallback_call(db, context, monkeypatch):
    monkeypatch.setenv(REQUEST_CAP, str(TOOLS_COST / 2))
    wire = Wire(httpx.ConnectError("down"))
    call = governed(db, context, wire, "free", "priced")
    with pytest.raises(RunRefusal, match="budget_limit_exceeded"):
        await call(MESSAGES, TOOLS)
    assert len(wire.sent) == 1 and call.failovers == []


@pytest.mark.parametrize("cap", [REQUEST_CAP, SESSION_CAP, "daily_token_limit", "daily_cost_limit"])
async def test_tools_of_unknown_size_are_refused_under_any_size_cap(db, context, monkeypatch, cap):
    if cap.startswith("daily"):
        await add_policy(db, context, **{cap: 1_000_000})
    else:
        monkeypatch.setenv(cap, "1000")
    wire = Wire()
    with pytest.raises(RunRefusal, match="budget_request_size_unknown"):
        await governed(db, context, wire, "priced")(MESSAGES, UNSIZED_TOOLS)
    assert wire.sent == []


async def test_uncapped_tools_of_unknown_size_are_sent_without_an_authorized_cost(db, context):
    wire = Wire()
    await governed(db, context, wire, "priced")(MESSAGES, UNSIZED_TOOLS)
    assert wire.authorized == [None]
    assert wire.sent == [(MESSAGES, UNSIZED_TOOLS)]


async def test_a_request_count_limit_still_applies_to_tools_of_unknown_size(db, context):
    await add_policy(db, context, daily_request_limit=1)
    wire = Wire()
    with pytest.raises(RunRefusal, match="budget_limit_exceeded"):
        await governed(db, context, wire, "priced")(MESSAGES, UNSIZED_TOOLS)
    assert wire.sent == []
