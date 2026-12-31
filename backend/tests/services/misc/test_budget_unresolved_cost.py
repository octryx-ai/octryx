"""A possibly billed attempt whose cost was never reported is not free under a session or period cost cap."""

from __future__ import annotations

import logging
from datetime import timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.exceptions.tool import BudgetLimitExceededError
from app.models import BudgetAlert, LLMProvider
from app.services.budget.enforcement import enforce_budget_limits
from app.services.budget.policy_scope import _load_usage_snapshot
from app.services.budget.unpriced_guard import set_unpriced_model_policy
from app.services.governed_agent_run.attempt_settlement import COST_STATUS_UNKNOWN
from app.services.system_config import (
    AGENT_REQUEST_COST_LIMIT_USD_KEY,
    AGENT_SESSION_COST_LIMIT_USD_KEY,
    set_system_config_value,
)
from tests.observability_support import user_with_role
from tests.quota_governance_support import _add_usage, _make_policy, _make_session, _uid

ZERO = Decimal("0")
LOGGER = "app.services.budget.unresolved_cost"


async def _configure(db, *, policy: str, session_cap: str = "0") -> None:
    await set_unpriced_model_policy(db, policy)
    await set_system_config_value(db, key=AGENT_REQUEST_COST_LIMIT_USD_KEY, value="0")
    await set_system_config_value(db, key=AGENT_SESSION_COST_LIMIT_USD_KEY, value=session_cap)
    await db.commit()


async def _unknown(db, session, *, provider: str = "openai", **kwargs):
    event = await _add_usage(db, session_id=session.id, user_id=session.user_id, tokens_in=0, tokens_out=0,
                             cost=ZERO, provider=provider, **kwargs)
    event.cost_status = COST_STATUS_UNKNOWN
    await db.commit()
    return event


async def _enforce(db, session, **kwargs):
    return await enforce_budget_limits(
        db, session_id=session.id, user_id=session.user_id, project_id=None, runtimes=[],
        messages=[{"role": "user", "content": "hello"}], max_completion_tokens=0, approx_chars_per_token=4, **kwargs)


async def _alerts(db, policy) -> list[BudgetAlert]:
    return list((await db.execute(select(BudgetAlert).where(BudgetAlert.policy_id == policy.id))).scalars())


@pytest.mark.asyncio
async def test_block_refuses_a_session_with_an_unresolved_cost(db, auth_user):
    session = await _make_session(db, user_id=auth_user.id)
    await _configure(db, policy="block", session_cap="5")
    await _enforce(db, session)
    await _unknown(db, session)

    with pytest.raises(BudgetLimitExceededError) as refused:
        await _enforce(db, session)

    assert refused.value.state == "needs_configuration"
    assert refused.value.reason == "unresolved_cost_under_cost_cap"
    assert refused.value.unresolved_attempts == 1
    assert refused.value.projected_value == ZERO and refused.value.limit_value == Decimal("5")
    assert "did not report" in str(refused.value)


@pytest.mark.asyncio
async def test_warn_allows_the_session_and_logs_the_unresolved_cost(db, auth_user, caplog):
    session = await _make_session(db, user_id=auth_user.id)
    await _configure(db, policy="warn", session_cap="5")
    await _unknown(db, session)

    with caplog.at_level(logging.WARNING, logger=LOGGER):
        assert await _enforce(db, session) == ZERO

    messages = [record.getMessage() for record in caplog.records if record.name == LOGGER]
    assert len(messages) == 1
    assert "budget_unresolved_cost" in messages[0] and "attempts=1" in messages[0] and session.id in messages[0]


@pytest.mark.asyncio
async def test_a_known_cost_over_the_cap_is_still_reported_as_exceeded(db, auth_user):
    session = await _make_session(db, user_id=auth_user.id)
    await _configure(db, policy="block", session_cap="5")
    await _add_usage(db, session_id=session.id, user_id=auth_user.id, cost=Decimal("6"))
    await _unknown(db, session)

    with pytest.raises(BudgetLimitExceededError) as refused:
        await _enforce(db, session)
    assert type(refused.value) is BudgetLimitExceededError
    assert refused.value.projected_value == Decimal("6")


@pytest.mark.asyncio
async def test_another_session_is_not_affected(db, auth_user):
    session, other = [await _make_session(db, user_id=auth_user.id) for _ in range(2)]
    await _configure(db, policy="block", session_cap="5")
    await _unknown(db, other)
    await _enforce(db, session)


@pytest.mark.asyncio
@pytest.mark.parametrize("period", ["daily", "weekly", "monthly", "never"])
async def test_block_refuses_under_a_period_cost_cap(db, period):
    user = await user_with_role(db, "viewer")
    session = await _make_session(db, user_id=user.id)
    await _configure(db, policy="block")
    column = "daily_cost_limit" if period == "never" else f"{period}_cost_limit"
    policy = await _make_policy(db, user_id=user.id, reset_period=period, **{column: Decimal("5")})
    await _unknown(db, session)

    with pytest.raises(BudgetLimitExceededError) as refused:
        await _enforce(db, session)

    assert refused.value.reason == "unresolved_cost_under_cost_cap"
    assert refused.value.policy_name == policy.name
    [alert] = await _alerts(db, policy)
    assert (alert.metric_name, alert.threshold_level) == ("unresolved_cost", "block")


@pytest.mark.asyncio
async def test_warn_records_one_alert_with_the_reported_cost_only(db):
    user = await user_with_role(db, "viewer")
    session = await _make_session(db, user_id=user.id)
    await _configure(db, policy="warn")
    policy = await _make_policy(db, user_id=user.id, daily_cost_limit=Decimal("5"))
    await _add_usage(db, session_id=session.id, user_id=user.id, cost=Decimal("1"))
    await _unknown(db, session)
    await _unknown(db, session)

    await _enforce(db, session)
    await _enforce(db, session)

    [alert] = await _alerts(db, policy)
    assert (alert.metric_name, alert.threshold_level) == ("unresolved_cost", "warning")
    assert (alert.current_value, alert.percent_used) == (Decimal("1"), 20)
    assert alert.details["unresolved_attempts"] == 2
    usage = await _load_usage_snapshot(db, policy=policy)
    assert (usage.cost, usage.requests, usage.unresolved_attempts) == (Decimal("1"), 3, 2)


@pytest.mark.asyncio
async def test_no_cost_cap_keeps_the_call_unaffected(db, caplog):
    user = await user_with_role(db, "viewer")
    session = await _make_session(db, user_id=user.id)
    await _configure(db, policy="block")
    policy = await _make_policy(db, user_id=user.id, daily_token_limit=100000)
    await _unknown(db, session)

    with caplog.at_level(logging.WARNING, logger=LOGGER):
        await _enforce(db, session)
    assert await _alerts(db, policy) == []
    assert not [record for record in caplog.records if record.name == LOGGER]


@pytest.mark.asyncio
async def test_only_attempts_of_the_policy_scope_and_window_count(db):
    user, stranger = await user_with_role(db, "viewer"), await user_with_role(db, "viewer")
    session, foreign = await _make_session(db, user_id=user.id), await _make_session(db, user_id=stranger.id)
    await _configure(db, policy="block")
    names = [f"provider-{_uid()[:8]}" for _ in range(2)]
    capped, other = [LLMProvider(id=_uid(), name=name, display_name=name, is_active=True) for name in names]
    db.add_all([capped, other])
    await db.commit()
    await _make_policy(db, user_id=user.id, provider_id=capped.id, daily_cost_limit=Decimal("5"))
    await _unknown(db, foreign, provider=capped.name)
    await _unknown(db, session, provider=other.name)
    old = await _unknown(db, session, provider=capped.name)
    old.created_at = old.created_at - timedelta(days=2)
    await db.commit()

    await _enforce(db, session, provider_id=capped.id)

    await _unknown(db, session, provider=capped.name)
    await _enforce(db, session, provider_id=other.id)
    with pytest.raises(BudgetLimitExceededError):
        await _enforce(db, session, provider_id=capped.id)
