"""Attempts the provider may have charged without reporting a cost, under a cumulative cost cap."""

from __future__ import annotations

import logging
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from .unpriced_guard import POLICY_BLOCK, UnpricedModelUnderCostCapError, unpriced_model_policy

logger = logging.getLogger(__name__)

METRIC_UNRESOLVED_COST = "unresolved_cost"
REASON_UNRESOLVED_COST = "unresolved_cost_under_cost_cap"


class UnresolvedCostUnderCostCapError(UnpricedModelUnderCostCapError):
    # A kind of the unpriced refusal, so every surface that explains that one explains this one.

    reason = REASON_UNRESOLVED_COST

    def __init__(self, *, policy_name: str, attempts: int, reported_cost: Decimal, limit_value: Decimal) -> None:
        super().__init__(provider_name="", model_id="")
        self.policy_name = policy_name
        self.projected_value = reported_cost
        self.limit_value = limit_value
        self.unresolved_attempts = attempts
        self.args = (unresolved_cost_message(policy_name, attempts) + " Raising the cap does not resolve this: "
                     "an administrator can set the unpriced model policy to warn in Runtime → Limits & budgets.",)


def unresolved_cost_message(policy_name: str, attempts: int) -> str:
    return (f"The cost cap '{policy_name}' cannot be checked: the provider did not report the cost of "
            f"{attempts} possibly billed model call(s).")


async def unresolved_cost_blocks(db: AsyncSession) -> bool:
    return await unpriced_model_policy(db) == POLICY_BLOCK


async def enforce_resolved_session_cost(
    db: AsyncSession, *, session_id: str, policy_name: str, attempts: int, reported_cost: Decimal, limit_value: Decimal
) -> None:
    if attempts <= 0:
        return
    if await unresolved_cost_blocks(db):
        raise UnresolvedCostUnderCostCapError(
            policy_name=policy_name, attempts=attempts, reported_cost=reported_cost, limit_value=limit_value)
    # The session cap has no budget policy row, and a budget alert needs one.
    logger.warning("budget_unresolved_cost session=%s attempts=%s reported_cost=%s limit=%s",
                   session_id, attempts, reported_cost, limit_value)


__all__ = [
    "METRIC_UNRESOLVED_COST",
    "REASON_UNRESOLVED_COST",
    "UnresolvedCostUnderCostCapError",
    "enforce_resolved_session_cost",
    "unresolved_cost_blocks",
    "unresolved_cost_message",
]
