"""Every platform model call is recorded once, for the person it was made for, with its model, tokens and cost, under
its dispatch owner; a workflow run's call also carries the run, its step and role."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ...models import WorkflowRun


def _attributed(run: WorkflowRun, role: str, row: Any) -> Any:
    from ..observability import attribution, live_state

    def field(name: str) -> Any:
        return getattr(run, name, None)

    return attribution.attach(row, run=field("id"), ticket=field("ticket_key"), workflow=field("workflow_key"),
                              workspace=field("project_id"), role=role, phase=field("current_node_id"),
                              epic=live_state.EPIC_OF_ITEM.get(str(field("work_item_id") or "")))


async def record_run_model_usage(db: AsyncSession, run: WorkflowRun, usage: Any, *, request_id: str, owner: str,
                                 role: str) -> None:
    from .records import main_session_id

    await record_model_usage(db, session_id=await main_session_id(db, run), user_id=run.requested_by, usage=usage,
                             request_id=request_id, owner=owner, attach=lambda row: _attributed(run, role, row))


async def record_model_usage(db: AsyncSession, *, session_id: str | None, user_id: str, usage: Any, request_id: str,
                             owner: str, attach: Any = None) -> None:
    from ...models import UsageEvent
    from ..budget import compute_usage_event_cost_attribution

    attach = attach or (lambda row: row)
    if usage is None or not session_id or not (usage.tokens_in or usage.tokens_out):
        return
    provider, model = (usage.provider or owner)[:100], (usage.model or "unknown")[:100]
    if getattr(usage, "route", "") == "seat":
        # The person's own subscription (``review.seat``): no platform cost; the run's budget still counts it at list
        # price (``octryx.model_guard.run_spend`` reads the model and tokens of this event).
        from ..budget.api_equivalent import api_equivalent_usd, stored
        from ..model_gateway.inbound.seat_transcript import SEAT_COST_SOURCE, SEAT_COST_STATUS

        equivalent = api_equivalent_usd(model, {"input_tokens": usage.tokens_in, "output_tokens": usage.tokens_out})
        db.add(attach(UsageEvent(
            id=str(uuid.uuid4()), session_id=session_id, user_id=user_id, provider=provider, model=model,
            tokens_in=usage.tokens_in, tokens_out=usage.tokens_out, cost=0, list_cost=stored(equivalent),
            cost_source=SEAT_COST_SOURCE,
            cost_status=SEAT_COST_STATUS, request_id=request_id, dispatch_owner=owner)))
        return
    attribution = await compute_usage_event_cost_attribution(
        db, provider=provider, model=model, tokens_in=usage.tokens_in, tokens_out=usage.tokens_out,
        driver=usage.driver or None)
    cost = attribution.cost
    if getattr(usage, "over_tier_in", 0) and getattr(usage, "tier_factor", 1) > 1:
        # Calls above the model's price tier cost the step's factor on all their tokens (``model.PRICE_TIERS``);
        # the catalog price is the one below the tier.
        over = await compute_usage_event_cost_attribution(
            db, provider=provider, model=model, tokens_in=usage.over_tier_in, tokens_out=usage.over_tier_out,
            driver=usage.driver or None)
        cost = cost + over.cost * (usage.tier_factor - 1)
    db.add(attach(UsageEvent(
        id=str(uuid.uuid4()), session_id=session_id, user_id=user_id, provider=provider, model=model,
        tokens_in=usage.tokens_in, tokens_out=usage.tokens_out, cost=cost,
        cost_source=attribution.cost_source or None, cost_status=attribution.status,
        request_id=request_id, dispatch_owner=owner)))


__all__ = ["record_model_usage", "record_run_model_usage"]
