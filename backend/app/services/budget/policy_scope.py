"""Which budget policies apply to a call, their reset window and limits, and the usage inside that window."""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import BudgetPolicy, LLMProvider, Session, UsageEvent
from ...models.runtime.budget import (
    RESET_PERIOD_DAILY,
    RESET_PERIOD_MONTHLY,
    RESET_PERIOD_WEEKLY,
)
from ...time_utils import utc_now
from ..model_cost.contract import COST_STATUS_GATEWAY_NOT_REPORTED
from .accounting import BudgetUsageSnapshot, _to_decimal

#: Written by ``governed_agent_run/attempt_settlement``, which already depends on this package.
COST_STATUS_UNKNOWN = "cost_unknown"
#: Statuses whose zero cost means "not reported"; a governed free or not billed call is a known zero instead.
UNRESOLVED_COST_STATUSES = (COST_STATUS_UNKNOWN, COST_STATUS_GATEWAY_NOT_REPORTED)
_RESETTING_PERIODS = (RESET_PERIOD_DAILY, RESET_PERIOD_WEEKLY, RESET_PERIOD_MONTHLY)
_IS_UNRESOLVED = UsageEvent.cost_status.in_(UNRESOLVED_COST_STATUSES)
_UNRESOLVED_ATTEMPTS = func.coalesce(func.sum(case((_IS_UNRESOLVED, 1), else_=0)), 0)


@dataclass(frozen=True, slots=True)
class PolicyCostStanding:
    limit: Any
    used: Decimal | None


async def _list_applicable_policies(
    db: AsyncSession,
    *,
    user_id: str,
    project_id: str | None,
    agent_chain_id: str | None = None,
    flow_definition_id: str | None = None,
    provider_ids: Collection[str] | None = (),
) -> list[BudgetPolicy]:
    # ``provider_ids`` are the providers the call may reach; None means they are not known, so any may be.
    stmt = select(BudgetPolicy).where(BudgetPolicy.is_active)
    rows = (await db.execute(stmt)).scalars().all()
    applicable: list[BudgetPolicy] = []
    for row in rows:
        # Skip policies whose scope doesn't match
        if row.user_id and row.user_id != user_id:
            continue
        if row.project_id and row.project_id != project_id:
            continue
        if row.agent_chain_id and row.agent_chain_id != agent_chain_id:
            continue
        if row.flow_definition_id and row.flow_definition_id != flow_definition_id:
            continue
        if row.provider_id:
            # provider_id on policy is an FK to llm_providers; compare by id
            if provider_ids is not None and row.provider_id not in provider_ids:
                continue
        # Policy must have at least one binding dimension
        has_scope = any([
            row.user_id,
            row.project_id,
            row.team_id,
            row.agent_chain_id,
            row.flow_definition_id,
            row.provider_id,
            row.domain_pack_id,
        ])
        if not has_scope:
            continue
        applicable.append(row)
    return applicable


def _policy_window(policy: BudgetPolicy, now: Any = None) -> tuple[Any, Any]:
    now = now or utc_now()
    period = (policy.reset_period or RESET_PERIOD_DAILY).lower()
    if period == RESET_PERIOD_DAILY:
        start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        end = start + timedelta(days=1)
    elif period == RESET_PERIOD_WEEKLY:
        # Monday-based ISO week
        today = now.date()
        monday = today - timedelta(days=today.weekday())
        start = now.replace(year=monday.year, month=monday.month, day=monday.day,
                            hour=0, minute=0, second=0, microsecond=0)
        end = start + timedelta(weeks=1)
    elif period == RESET_PERIOD_MONTHLY:
        start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        # First day of next month
        if now.month == 12:
            end = start.replace(year=now.year + 1, month=1)
        else:
            end = start.replace(month=now.month + 1)
    else:
        # never / unknown — use a very wide window (all time)
        start = datetime(2000, 1, 1)
        end = datetime(2099, 12, 31)
    return start, end


def current_period_start(policy: BudgetPolicy, now: datetime) -> datetime | None:
    period = (policy.reset_period or RESET_PERIOD_DAILY).lower()
    return _policy_window(policy, now)[0] if period in _RESETTING_PERIODS else None


def _get_limits_for_period(policy: BudgetPolicy) -> tuple[Any, Any, Any]:
    period = (policy.reset_period or RESET_PERIOD_DAILY).lower()
    if period == RESET_PERIOD_WEEKLY:
        return policy.weekly_request_limit, policy.weekly_token_limit, policy.weekly_cost_limit
    if period == RESET_PERIOD_MONTHLY:
        return policy.monthly_request_limit, policy.monthly_token_limit, policy.monthly_cost_limit
    return policy.daily_request_limit, policy.daily_token_limit, policy.daily_cost_limit  # daily or never


async def _load_usage_snapshot(
    db: AsyncSession,
    *,
    policy: BudgetPolicy,
) -> BudgetUsageSnapshot:
    start, end = _policy_window(policy)
    requests: Any = func.count(UsageEvent.id)
    if policy.provider_id:
        provider_name = select(LLMProvider.name).where(LLMProvider.id == policy.provider_id).scalar_subquery()
        of_provider = UsageEvent.provider == provider_name
        requests = func.coalesce(func.sum(case((of_provider, 1), else_=0)), 0)
    stmt = (
        select(
            requests,
            func.coalesce(func.sum(UsageEvent.tokens_in), 0),
            func.coalesce(func.sum(UsageEvent.tokens_out), 0),
            func.coalesce(func.sum(UsageEvent.cost), 0),
            _UNRESOLVED_ATTEMPTS,
        )
        .select_from(UsageEvent)
        .join(Session, Session.id == UsageEvent.session_id)
        .where(
            UsageEvent.created_at >= start,
            UsageEvent.created_at < end,
        )
    )
    if policy.user_id:
        stmt = stmt.where(UsageEvent.user_id == policy.user_id)
    if policy.project_id:
        stmt = stmt.where(Session.project_id == policy.project_id)
    if policy.agent_chain_id:
        stmt = stmt.where(UsageEvent.agent_chain_id == policy.agent_chain_id)
    if policy.flow_definition_id:
        stmt = stmt.where(UsageEvent.flow_definition_id == policy.flow_definition_id)
    if policy.provider_id:
        # An unresolved attempt without a provider may have been this one's: it leaves the cap unverifiable, but is
        # not counted as this provider's request.
        unattributed = and_(_IS_UNRESOLVED, func.coalesce(UsageEvent.provider, "") == "")
        stmt = stmt.where(or_(of_provider, unattributed))
    row = (await db.execute(stmt)).one()
    return BudgetUsageSnapshot(
        requests=int(row[0] or 0),
        tokens=int((row[1] or 0) + (row[2] or 0)),
        cost=_to_decimal(row[3]).quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP),
        unresolved_attempts=int(row[4] or 0),
    )


async def policy_cost_standing(db: AsyncSession, policy: BudgetPolicy) -> PolicyCostStanding:
    used = (await _load_usage_snapshot(db, policy=policy)).cost if policy.is_active else None
    return PolicyCostStanding(limit=_get_limits_for_period(policy)[2], used=used)


async def _load_session_usage_cost(db: AsyncSession, *, session_id: str) -> tuple[Decimal, int]:
    cost, unresolved = (
        await db.execute(
            select(func.coalesce(func.sum(UsageEvent.cost), 0), _UNRESOLVED_ATTEMPTS)
            .where(UsageEvent.session_id == session_id)
        )
    ).one()
    return _to_decimal(cost).quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP), int(unresolved or 0)
