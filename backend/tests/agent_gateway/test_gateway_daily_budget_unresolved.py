"""The per-user daily budget cannot be checked while a possibly billed call has no known cost."""

from __future__ import annotations

import logging
from datetime import timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest
from sqlalchemy import update

from app.models import UsageEvent, User
from app.services.agent_gateway.daily_budget import check_daily_budget
from app.services.budget.unpriced_guard import set_unpriced_model_policy
from app.services.gateway_requests.governed_dispatch import budget_refusal
from tests.agent_gateway.seat_presence_support import _workspace
from tests.agent_gateway.test_gateway_daily_budget import _spend
from tests.knowledge_evidence_seed_support import seed_member

LOGGER = "app.services.gateway_requests.governed_dispatch"


@pytest.fixture
async def member(db):
    workspace_id = await _workspace(db)
    return workspace_id, await seed_member(db, workspace_id=workspace_id, role="member")


async def _unknown(db, user_id: str, *, status: str = "cost_unknown", gateway: bool = True, **values) -> None:
    await _spend(db, user_id, "0", gateway=gateway)
    await db.execute(update(UsageEvent).where(UsageEvent.user_id == user_id, UsageEvent.cost == 0)
                     .values(cost_status=status, **values))
    await db.commit()


async def _check(db, member):
    return await check_daily_budget(db, user_id=member[1], workspace_id=member[0])


async def _dispatch_refusal(db, member):
    return await budget_refusal(
        db, identity=SimpleNamespace(user=await db.get(User, member[1]), workspace_id=member[0]), session_id="none",
        body={"messages": [{"role": "user", "content": "hello"}], "max_tokens": 1}, tools=None,
        admitted=SimpleNamespace(provider_name="gateway", entry=SimpleNamespace(alias="alias")))


@pytest.mark.parametrize("status", ["cost_unknown", "gateway_cost_not_reported"])
async def test_block_refuses_only_the_user_with_the_unknown_charge(db, member, status):
    await set_unpriced_model_policy(db, "block")
    await _spend(db, member[1], "1.50")
    await _unknown(db, member[1], status=status)
    other = await seed_member(db, workspace_id=member[0], role="member")

    decision = await _check(db, member)
    assert (decision.state, decision.reason, decision.spent_usd) == (
        "needs_configuration", "unresolved_cost_under_cost_cap", Decimal("1.50"))
    assert "did not report the cost of 1 " in decision.hint() and "resets at" in decision.hint()
    refused = await _dispatch_refusal(db, member)
    assert (refused.reason, refused.http_status) == ("unresolved_cost_under_cost_cap", 403)
    assert (await _check(db, (member[0], other))).allowed


async def test_warn_serves_the_call_and_logs_the_unknown_charge(db, member, caplog):
    await set_unpriced_model_policy(db, "warn")
    await _unknown(db, member[1])

    with caplog.at_level(logging.WARNING, logger=LOGGER):
        refused = await _dispatch_refusal(db, member)

    assert refused is None or refused.reason != "unresolved_cost_under_cost_cap"
    assert (await _check(db, member)).allowed
    [message] = [record.getMessage() for record in caplog.records if record.name == LOGGER]
    assert "gateway_daily_budget_unresolved_cost" in message and "attempts=1" in message


@pytest.mark.parametrize("values", [
    {"gateway": False}, {"status": "governed_free"}, {"created_at": None},
], ids=["another-surface", "free", "yesterday"])
async def test_block_ignores_charges_outside_the_budget(db, member, values):
    from app.time_utils import utc_now

    await set_unpriced_model_policy(db, "block")
    if "created_at" in values:
        values = {"created_at": utc_now() - timedelta(days=1)}
    await _unknown(db, member[1], **values)
    assert (await _check(db, member)).allowed


async def test_a_spent_budget_is_still_reported_as_exhausted(db, member):
    await set_unpriced_model_policy(db, "block")
    await _spend(db, member[1], "200")
    await _unknown(db, member[1])
    assert (await _check(db, member)).reason == "gateway_daily_budget_exhausted"
