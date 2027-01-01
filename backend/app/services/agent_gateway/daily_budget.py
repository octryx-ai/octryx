"""The per-user daily budget for octryx-claude sessions, checked before every model dispatch."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Session, UsageEvent
from ...time_utils import utc_now
from ..agent_gateway.policy import load_workspace_policy
from ..budget.policy_scope import UNRESOLVED_COST_STATUSES
from ..budget.unresolved_cost import REASON_UNRESOLVED_COST, unresolved_cost_blocks, unresolved_cost_message
from ..gateway_contract.agent import (
    EXTERNAL_AGENT_TYPE,
    GATEWAY_EXTERNAL_SOURCE,
    STATE_ALLOWED,
    STATE_DENIED,
    STATE_NEEDS_CONFIGURATION,
)

REASON_POLICY_INVALID = "gateway_policy_invalid"
REASON_DAILY_BUDGET_EXHAUSTED = "gateway_daily_budget_exhausted"


@dataclass(frozen=True, slots=True)
class DailyBudgetDecision:
    state: str
    reason: str = ""
    limit_usd: Decimal | None = None
    spent_usd: Decimal = Decimal("0")
    resets_at: datetime | None = None
    # Possibly billed calls of the day whose cost was never reported; ``spent_usd`` does not include them.
    unresolved_attempts: int = 0

    @property
    def allowed(self) -> bool:
        return self.state == STATE_ALLOWED

    def hint(self) -> str:
        if self.reason == REASON_DAILY_BUDGET_EXHAUSTED and self.limit_usd is not None and self.resets_at:
            return (
                f"Your octryx-claude budget of {self.limit_usd:.2f} USD for today is used up "
                f"({self.spent_usd:.2f} USD spent). It resets at {self.resets_at:%Y-%m-%d %H:%M} UTC."
            )
        if self.reason == REASON_UNRESOLVED_COST and self.resets_at:
            return (
                f"{unresolved_cost_message('octryx-claude daily budget', self.unresolved_attempts)} "
                f"It resets at {self.resets_at:%Y-%m-%d %H:%M} UTC; before that, an administrator can set the "
                "unpriced model policy to warn in Runtime → Limits & budgets."
            )
        return "The Workspace's agent_gateway_policy is invalid. Ask your Octryx administrator."


def utc_day_window(now: datetime) -> tuple[datetime, datetime]:
    # Naive, like the stored timestamps.
    start = now.replace(hour=0, minute=0, second=0, microsecond=0, tzinfo=None)
    return start, start + timedelta(days=1)


async def gateway_spend_today(db: AsyncSession, *, user_id: str, day_start: datetime) -> tuple[Decimal, int]:
    unresolved = case((UsageEvent.cost_status.in_(UNRESOLVED_COST_STATUSES), 1), else_=0)
    total, attempts = (
        await db.execute(
            select(func.coalesce(func.sum(UsageEvent.cost), 0), func.coalesce(func.sum(unresolved), 0))
            .join(Session, Session.id == UsageEvent.session_id)
            .where(
                UsageEvent.user_id == user_id,
                UsageEvent.created_at >= day_start,
                Session.agent_type == EXTERNAL_AGENT_TYPE,
                Session.metadata_["external_source"].as_string() == GATEWAY_EXTERNAL_SOURCE,
            )
        )
    ).one()
    return Decimal(str(total or 0)), int(attempts or 0)


async def check_daily_budget(
    db: AsyncSession,
    *,
    user_id: str,
    workspace_id: str,
    now: datetime | None = None,
) -> DailyBudgetDecision:
    load = await load_workspace_policy(db, workspace_id)
    if load.policy is None:
        return DailyBudgetDecision(STATE_NEEDS_CONFIGURATION, REASON_POLICY_INVALID)
    limit = load.policy.daily_budget_usd
    day_start, day_end = utc_day_window(now or utc_now())
    spent, unresolved = await gateway_spend_today(db, user_id=user_id, day_start=day_start)
    # The call that crosses the limit is still served: its cost is known only after the model answers.
    if spent >= limit:
        return DailyBudgetDecision(STATE_DENIED, REASON_DAILY_BUDGET_EXHAUSTED, limit, spent, day_end, unresolved)
    if unresolved and await unresolved_cost_blocks(db):
        return DailyBudgetDecision(
            STATE_NEEDS_CONFIGURATION, REASON_UNRESOLVED_COST, limit, spent, day_end, unresolved)
    return DailyBudgetDecision(STATE_ALLOWED, "", limit, spent, day_end, unresolved)


__all__ = [
    "REASON_DAILY_BUDGET_EXHAUSTED",
    "REASON_POLICY_INVALID",
    "DailyBudgetDecision",
    "check_daily_budget",
    "gateway_spend_today",
    "utc_day_window",
]
