"""What other services read of a budget policy: when its period began, and its cost cap with the cost used in it."""

from __future__ import annotations

from datetime import datetime

import pytest

from app.models import BudgetPolicy
from app.services.budget.policy_scope import current_period_start, policy_cost_standing

NOW = datetime(2026, 12, 25, 15, 30)  # a Friday


@pytest.mark.parametrize(("period", "start"), [
    ("daily", datetime(2026, 12, 25)),
    (None, datetime(2026, 12, 25)),
    ("Weekly", datetime(2026, 12, 21)),
    ("monthly", datetime(2026, 12, 1)),
    ("never", None),
])
def test_a_period_starts_at_its_reset_and_a_policy_that_never_resets_has_none(period, start):
    assert current_period_start(BudgetPolicy(name="Cap", reset_period=period), NOW) == start


@pytest.mark.asyncio
async def test_an_inactive_policy_shows_its_cap_but_is_not_measured(db):
    policy = BudgetPolicy(name="Cap", user_id="nobody", reset_period="monthly", daily_cost_limit=1,
                          monthly_cost_limit=800, is_active=False)
    paused = await policy_cost_standing(db, policy)
    assert (paused.limit, paused.used) == (800, None)

    policy.is_active = True
    assert (await policy_cost_standing(db, policy)).used == 0
