"""The catalog row of one model a provider sync lists: created when missing, its missing gateway price filled."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import LLMModel, LLMProvider
from ..model_catalog.pricing_reconcile import fill_missing_gateway_pricing, reconcile_gateway_pricing


async def create_synced_model_if_missing(
    db: AsyncSession,
    *,
    provider: LLMProvider,
    model_payload: dict[str, object],
    actor_user_id: str | None,
) -> LLMModel | None:
    model_id = model_payload.get("id")
    if not isinstance(model_id, str) or not model_id:
        return None

    existing = (
        await db.execute(
            select(LLMModel).where(
                LLMModel.provider_id == provider.id,
                LLMModel.model_id == model_id,
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        # An audit record needs a person: a sync without one never changes a stored price.
        if actor_user_id:
            reconcile_gateway_pricing(db, provider, existing, actor_id=actor_user_id)
        return None

    display_name = model_payload.get("name")
    context_length = model_payload.get("context_length")
    model = LLMModel(
        id=str(uuid.uuid4()),
        provider_id=provider.id,
        model_id=model_id,
        display_name=display_name if isinstance(display_name, str) else model_id,
        context_length=context_length if isinstance(context_length, int) else None,
        supports_streaming=True,
        supports_tools=bool(model_payload.get("supports_tools", False)),
        supports_vision=bool(model_payload.get("supports_vision", False)),
    )
    fill_missing_gateway_pricing(provider, model)
    return model


__all__ = ["create_synced_model_if_missing"]
