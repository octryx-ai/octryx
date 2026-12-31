"""The estimate of each request must fit what earlier steps left of the analysis' own cost cap."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any

import httpx
import pytest

from app.agent.contracts.limits import APPROX_CHARS_PER_TOKEN
from app.models import LLMModel, LLMProvider, Session
from app.services.gateway_contract.errors import gateway_transport_error
from app.services.governed_agent_run.context import ExecutionContext
from app.services.governed_agent_run.refusals import RunRefusal
from app.services.model_dispatch.turn import current_turn
from app.services.work_item_analysis.governed_run import CappedModelCall
from app.services.work_item_analysis.run_allowance import analysis_allowance
from app.services.work_item_analysis.runner import analyze_work_item
from tests.knowledge_evidence_seed_support import seed_member, seed_workspace
from tests.work_item_analysis.support import (
    ALIAS,
    GATEWAY_RUNTIME,
    Scripted,
    analysis,
    final,
    run_options,
    seed_env,
    tool_call,
)

MESSAGES = [{"role": "user", "content": "hello"}]
TOOLS = [{"type": "function", "function": {"name": "noop", "parameters": {}}}]
MAX_TOKENS = 1000
# Per million tokens, so one request that may use MAX_TOKENS of output is estimated at 0.01.
OUTPUT_PRICE = Decimal("10")
ESTIMATE = Decimal("0.01")


def served(cost: str) -> dict[str, Any]:
    return {"content": "served", "tool_calls": None,
            "usage": {"prompt_tokens": 10, "completion_tokens": 5, "cost": float(cost),
                      "cost_source": "gateway_reported"}}


def runtime(alias: str, **overrides: Any) -> dict[str, Any]:
    return {"provider_name": f"gateway-{alias}", "driver": "litellm_gateway", "model": alias,
            "target_id": f"target-{alias}", "priority": 1, "max_runtime_retries": 0, "max_context_retries": 0,
            "max_malformed_retries": 0, **overrides}


class Wire:
    def __init__(self, *outcomes: Any) -> None:
        self.outcomes = list(outcomes)
        self.models: list[str] = []
        self.authorized: list[Decimal | None] = []

    def __call__(self, **_kwargs: Any) -> Wire:
        return self

    async def chat(self, *, model: str = "", **_kwargs: Any) -> dict[str, Any]:
        turn = current_turn()
        attempt_id = turn.before_send()
        self.models.append(model)
        self.authorized.append(turn.authorized_usd)
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, httpx.ConnectError):
            turn.record_outcome(attempt_id, possible_charge=False)
            raise gateway_transport_error(outcome)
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


async def price(db, provider_name: str, alias: str, *, prompt: Decimal | int = 0,
                output: Decimal | int = OUTPUT_PRICE) -> None:
    provider = LLMProvider(id=str(uuid.uuid4()), name=provider_name, driver="litellm_gateway", display_name=alias,
                           is_active=True)
    db.add_all([provider, LLMModel(id=str(uuid.uuid4()), provider_id=provider.id, model_id=alias,
                                   pricing_input=prompt, pricing_output=output, is_active=True)])
    await db.commit()


def capped(db, context: ExecutionContext, wire: Wire, cap: Decimal, *runtimes: dict[str, Any]) -> CappedModelCall:
    return CappedModelCall(db, context, list(runtimes), get_provider=wire, max_tokens=MAX_TOKENS,
                           dispatch_owner="work_item_analysis", cost_cap_usd=cap, allowance=analysis_allowance(12))


@pytest.mark.parametrize("cap", [ESTIMATE / 2, ESTIMATE], ids=["above", "exactly-at"])
async def test_a_first_request_estimated_to_use_up_the_cap_is_not_sent(db, context, cap):
    await price(db, "gateway-primary", "primary")
    wire = Wire(served("0.001"))
    call = capped(db, context, wire, cap, runtime("primary"))
    with pytest.raises(RunRefusal, match="cost_cap_reached"):
        await call(MESSAGES, None)
    assert wire.models == [] and call.cost_usd == 0


async def test_a_later_request_must_fit_what_earlier_ones_left(db, context):
    await price(db, "gateway-primary", "primary")
    wire = Wire(served("0.006"), served("0.006"), served("0.006"))
    call = capped(db, context, wire, Decimal("0.02"), runtime("primary"))
    await call(MESSAGES, None)
    await call(MESSAGES, None)
    with pytest.raises(RunRefusal, match="cost_cap_reached"):
        await call(MESSAGES, None)  # 0.012 is spent, below the cap, but 0.01 more would pass it
    assert len(wire.models) == 2 and call.cost_usd == Decimal("0.012")
    assert wire.authorized == [ESTIMATE, ESTIMATE]  # the parent's estimate still reaches the turn


async def test_tool_definitions_count_towards_the_estimate(db, context):
    await price(db, "gateway-primary", "primary", prompt=1000, output=0)
    tools = [{"type": "function", "function": {"name": "noop", "parameters": {},
                                               "description": "x" * (100 * APPROX_CHARS_PER_TOKEN)}}]
    wire = Wire(served("0.001"))
    call = capped(db, context, wire, Decimal("0.1"), runtime("primary"))
    await call(MESSAGES, None)
    with pytest.raises(RunRefusal, match="cost_cap_reached"):
        await call(MESSAGES, tools)
    assert len(wire.models) == 1


async def test_a_switch_to_an_alias_that_does_not_fit_sends_nothing_to_it(db, context):
    await price(db, "gateway-primary", "primary")
    await price(db, "gateway-backup", "backup", output=OUTPUT_PRICE * 10)
    wire = Wire(served("0.001"), httpx.ConnectError("down"), served("0.001"))
    call = capped(db, context, wire, Decimal("0.05"), runtime("primary"), runtime("backup", priority=2))
    await call(MESSAGES, TOOLS)
    with pytest.raises(RunRefusal, match="cost_cap_reached"):
        await call(MESSAGES, TOOLS)
    assert wire.models == ["primary", "primary"] and call.failovers == []


async def test_a_switch_to_an_alias_that_fits_is_served(db, context):
    await price(db, "gateway-primary", "primary")
    await price(db, "gateway-backup", "backup")
    wire = Wire(httpx.ConnectError("down"), served("0.001"))
    call = capped(db, context, wire, Decimal("0.05"), runtime("primary"), runtime("backup", priority=2))
    await call(MESSAGES, TOOLS)
    assert wire.models == ["primary", "backup"] and [fact["to_alias"] for fact in call.failovers] == ["backup"]


async def test_a_request_of_unknown_size_is_refused_under_the_run_cap(db, context, monkeypatch):
    async def unmeasured(*_args: Any, **_kwargs: Any) -> None:
        return None  # what the parent reports when no platform cap applies

    monkeypatch.setattr("app.services.governed_agent_run.model_call.messages_with_tool_definitions", unmeasured)
    wire = Wire(served("0.001"))
    with pytest.raises(RunRefusal, match="budget_request_size_unknown"):
        await capped(db, context, wire, Decimal("1"), runtime("primary"))(MESSAGES, TOOLS)
    assert wire.models == []


async def test_an_unpriced_alias_is_still_limited_by_its_reported_cost(db, context):
    wire = Wire(served("0.03"), served("0.03"), served("0.03"))
    call = capped(db, context, wire, Decimal("0.05"), runtime("primary"))
    await call(MESSAGES, None)
    await call(MESSAGES, None)
    with pytest.raises(RunRefusal, match="cost_cap_reached"):
        await call(MESSAGES, None)
    assert len(wire.models) == 2


async def test_the_analysis_stops_after_a_tool_step_that_leaves_too_little(db, monkeypatch):
    env = await seed_env(db, monkeypatch, settings={"model_policy": "analysis-policy@1", "cost_cap_usd": 0.15,
                                                    "max_output_tokens": 1024})
    await price(db, GATEWAY_RUNTIME["provider_name"], ALIAS, output=100)
    search = tool_call("knowledge_search", {"query": "x"})
    search["usage"].update(cost=0.1, cost_source="gateway_reported")
    scripted = Scripted([search, final(analysis())])
    answer = await analyze_work_item(db, item=env.item, user=env.user, **run_options(scripted))
    assert (answer["status"], answer["error_code"]) == ("failed", "cost_cap_reached")
    assert len(scripted.seen) == 1 and answer["cost_usd"] == pytest.approx(0.1)
    assert len(env.knowledge_calls) == 1
