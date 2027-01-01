"""A provider's cap applies to every call that may reach the provider, and to no other call."""

from __future__ import annotations

from decimal import Decimal

import pytest

from app.exceptions.tool import BudgetLimitExceededError
from app.models import LLMModel, LLMProvider
from app.services.budget.enforcement import enforce_budget_limits
from app.services.budget.policy_scope import _load_usage_snapshot
from app.services.budget.tool_definitions import RequestSizeUnknownError, messages_with_tool_definitions
from app.services.budget.unpriced_guard import UnpricedModelUnderCostCapError, set_unpriced_model_policy
from app.services.system_config import (
    AGENT_REQUEST_COST_LIMIT_USD_KEY,
    AGENT_SESSION_COST_LIMIT_USD_KEY,
    set_system_config_value,
)
from tests.knowledge_evidence_seed_support import seed_workspace
from tests.observability_support import user_with_role
from tests.quota_governance_support import _add_usage, _make_policy, _make_session, _uid

ZERO = Decimal("0")
CAP = Decimal("5")
UNSIZED_TOOLS = [{"type": "function", "function": {"name": "lookup", "parameters": {"enum": {"a", "b"}}}}]


@pytest.fixture
async def session(db):
    user = await user_with_role(db, "viewer")
    await set_unpriced_model_policy(db, "block")
    for key in (AGENT_REQUEST_COST_LIMIT_USD_KEY, AGENT_SESSION_COST_LIMIT_USD_KEY):
        await set_system_config_value(db, key=key, value="0")
    await db.commit()
    return await _make_session(db, user_id=user.id)


async def _provider(db, *, price: float | None = 0.0, name: str | None = None, project_id: str | None = None):
    name = name or f"provider-{_uid()[:8]}"
    provider = LLMProvider(id=_uid(), name=name, display_name=name, driver="openai", is_active=True,
                           project_id=project_id)
    db.add(provider)
    await db.flush()
    db.add(LLMModel(id=_uid(), provider_id=provider.id, model_id="alias", pricing_input=price, pricing_output=price,
                    is_active=True))
    await db.commit()
    return provider


def _runtime(provider, **overrides):
    return {"provider_id": provider.id, "provider_name": provider.name, "driver": "openai", "model": "alias",
            **overrides}


async def _enforce(db, session, *runtimes, **kwargs):
    return await enforce_budget_limits(
        db, session_id=session.id, user_id=session.user_id, project_id=None, runtimes=list(runtimes),
        messages=[{"role": "user", "content": "hello"}], max_completion_tokens=1_000_000, approx_chars_per_token=4,
        **kwargs)


async def _row(db, session, provider_name: str | None, status: str, cost: Decimal = ZERO) -> None:
    event = await _add_usage(db, session_id=session.id, user_id=session.user_id, tokens_in=0, tokens_out=0,
                             cost=cost, provider=provider_name, model="alias")
    event.cost_status = status
    await db.commit()


async def test_a_runtime_activates_the_cap_of_its_provider(db, session):
    capped, other = await _provider(db), await _provider(db)
    await _make_policy(db, provider_id=capped.id, daily_cost_limit=CAP)
    await _row(db, session, capped.name, "priced", CAP)

    await _enforce(db, session, _runtime(other))
    with pytest.raises(BudgetLimitExceededError):
        await _enforce(db, session, _runtime(capped))


@pytest.mark.parametrize("position", [0, 1])
async def test_any_fallback_provider_of_the_chain_activates_its_cap(db, session, position):
    providers = [await _provider(db), await _provider(db)]
    await _make_policy(db, provider_id=providers[position].id, daily_request_limit=1)
    with pytest.raises(BudgetLimitExceededError):
        await _enforce(db, session, *map(_runtime, providers))


async def test_the_explicit_provider_does_not_replace_the_providers_of_the_chain(db, session):
    capped, other = await _provider(db), await _provider(db)
    await _make_policy(db, provider_id=capped.id, daily_request_limit=1)
    with pytest.raises(BudgetLimitExceededError):
        await _enforce(db, session, _runtime(capped), provider_id=other.id)


async def test_a_provider_cap_keeps_its_other_scopes(db, session):
    capped, stranger = await _provider(db), await user_with_role(db, "viewer")
    await _make_policy(db, provider_id=capped.id, user_id=stranger.id, daily_request_limit=1)
    await _enforce(db, session, _runtime(capped))


async def test_a_runtime_without_an_id_is_identified_by_its_provider_name(db, session):
    capped = await _provider(db)
    await _make_policy(db, provider_id=capped.id, daily_request_limit=1)
    with pytest.raises(BudgetLimitExceededError):
        await _enforce(db, session, _runtime(capped, provider_id=None))


async def test_a_name_does_not_reach_the_provider_of_another_workspace(db, session):
    shared = await _provider(db)
    foreign = await _provider(db, name=shared.name, project_id=await seed_workspace(db))
    await _make_policy(db, provider_id=foreign.id, daily_request_limit=1)
    await _enforce(db, session, _runtime(shared, provider_id=None))


async def test_only_the_estimate_of_the_capped_provider_counts_against_its_cap(db, session):
    capped, expensive = await _provider(db, price=1.0), await _provider(db, price=100.0)
    await _make_policy(db, provider_id=capped.id, daily_cost_limit=CAP)
    assert await _enforce(db, session, _runtime(capped), _runtime(expensive)) >= Decimal("100")


async def test_a_provider_cost_cap_refuses_only_its_own_unpriced_model(db, session):
    unpriced, priced = await _provider(db, price=None), await _provider(db)
    await _make_policy(db, provider_id=priced.id, daily_cost_limit=CAP)
    await _enforce(db, session, _runtime(priced), _runtime(unpriced))

    await _make_policy(db, provider_id=unpriced.id, daily_cost_limit=CAP)
    with pytest.raises(UnpricedModelUnderCostCapError):
        await _enforce(db, session, _runtime(priced), _runtime(unpriced))


@pytest.mark.parametrize("status", ["cost_unknown", "gateway_cost_not_reported"])
async def test_an_unreported_cost_is_unresolved_under_the_provider_cap(db, session, status):
    capped, other = await _provider(db), await _provider(db)
    policy = await _make_policy(db, provider_id=capped.id, daily_cost_limit=CAP)
    await _row(db, session, other.name, status)
    await _enforce(db, session, _runtime(capped))

    await _row(db, session, capped.name, status)
    with pytest.raises(BudgetLimitExceededError) as refused:
        await _enforce(db, session, _runtime(capped))
    assert refused.value.reason == "unresolved_cost_under_cost_cap"
    usage = await _load_usage_snapshot(db, policy=policy)
    assert (usage.cost, usage.requests, usage.unresolved_attempts) == (ZERO, 1, 1)


async def test_an_unreported_gateway_cost_is_unresolved_under_the_session_cap(db, session):
    provider = await _provider(db)
    await set_system_config_value(db, key=AGENT_SESSION_COST_LIMIT_USD_KEY, value="5")
    await _row(db, session, provider.name, "gateway_cost_not_reported")
    with pytest.raises(BudgetLimitExceededError) as refused:
        await _enforce(db, session, _runtime(provider))
    assert refused.value.reason == "unresolved_cost_under_cost_cap"


@pytest.mark.parametrize("name", [None, ""])
async def test_an_attempt_of_an_unknown_provider_is_unresolved_but_never_charged(db, session, name):
    capped = await _provider(db)
    policy = await _make_policy(db, provider_id=capped.id, daily_cost_limit=CAP)
    await _row(db, session, name, "cost_unknown")

    usage = await _load_usage_snapshot(db, policy=policy)
    assert (usage.cost, usage.tokens, usage.requests, usage.unresolved_attempts) == (ZERO, 0, 0, 1)
    with pytest.raises(BudgetLimitExceededError) as refused:
        await _enforce(db, session, _runtime(capped))
    assert refused.value.reason == "unresolved_cost_under_cost_cap"


@pytest.mark.parametrize("status", ["governed_free", "not_billed_to_platform", "priced"])
async def test_a_genuinely_free_call_is_resolved(db, session, status):
    capped = await _provider(db)
    policy = await _make_policy(db, provider_id=capped.id, daily_cost_limit=CAP)
    await _row(db, session, capped.name, status)
    await _row(db, session, None, status)

    await _enforce(db, session, _runtime(capped))
    usage = await _load_usage_snapshot(db, policy=policy)
    assert (usage.requests, usage.unresolved_attempts) == (1, 0)


async def test_tools_of_unknown_size_are_refused_when_only_a_provider_has_a_cap(db, session):
    capped = await _provider(db)
    await _make_policy(db, provider_id=capped.id, daily_cost_limit=CAP)
    with pytest.raises(RequestSizeUnknownError):
        await messages_with_tool_definitions(db, [], UNSIZED_TOOLS, user_id=session.user_id, project_id=None)
