"""The classification policy with the models cleared per level, derived from the gateway aliases and the catalog."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.gateway_contract.alias_catalog import admitted_alias_entries

from ...models import LLMModel, LLMProvider
from ..data_classification.levels import ensure_level_registry, level_registry
from ..data_classification.policy_matrix import load_classification_policy
from ..data_classification.policy_rules import ClassificationPolicy
from ..gateway_contract.driver import LITELLM_GATEWAY_DRIVER


def _rank(level: Any) -> int:
    rank = level_registry().rank(level) if level else None
    return -1 if rank is None else rank


async def cleared_aliases_by_level(db: AsyncSession) -> dict[str, tuple[str, ...]]:
    providers = (
        await db.execute(
            select(LLMProvider.id, LLMProvider.config_json).where(
                LLMProvider.is_active.is_(True), LLMProvider.driver == LITELLM_GATEWAY_DRIVER
            )
        )
    ).all()
    if not providers:
        # No gateway connection: there is no catalog model to derive from, and a gateway dispatch is still bound
        # by the alias' own data-policy gate. No level narrows (an empty mapping), rather than "none allowed".
        return {}
    rows = {
        (provider_id, model_id): (is_active, cleared)
        for provider_id, model_id, is_active, cleared in (
            await db.execute(
                select(LLMModel.provider_id, LLMModel.model_id, LLMModel.is_active, LLMModel.cleared_up_to).where(
                    LLMModel.provider_id.in_([provider_id for provider_id, _config in providers])
                )
            )
        ).all()
    }
    clearance: dict[str, str | None] = {}
    for provider_id, config in providers:
        for entry in admitted_alias_entries(config):
            row = rows.get((provider_id, entry.alias))
            if row is None:
                level = entry.data_policy_class
            else:
                level = row[1] if row[0] else None
            # The same alias on two gateway providers: the more permissive row wins (either can serve it).
            if entry.alias not in clearance or _rank(level) > _rank(clearance[entry.alias]):
                clearance[entry.alias] = level
    # Every level has a rank, so an alias without a clearance (rank -1) is cleared for none.
    return {
        level: tuple(sorted(alias for alias, cleared in clearance.items() if _rank(cleared) >= _rank(level)))
        for level in level_registry().order
    }


async def load_level_policy(db: AsyncSession) -> ClassificationPolicy:
    await ensure_level_registry(db)  # the levels the clearance is derived for, with another worker's publish
    return await load_classification_policy(db, derived_model_aliases=await cleared_aliases_by_level(db))


async def model_allowlists(db: AsyncSession) -> dict[str, frozenset[str]]:
    return (await load_level_policy(db)).model_allowlists()


__all__ = ["cleared_aliases_by_level", "load_level_policy", "model_allowlists"]
