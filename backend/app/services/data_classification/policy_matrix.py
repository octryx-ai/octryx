"""The instance-wide classification policy matrix: what each data classification level allows."""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import replace
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import SystemConfig
from .policy_rules import DEFAULT_POLICY, POLICY_MATRIX_CONFIG_KEY, ClassificationPolicy, LevelRules
from .policy_validation import _decoded


# The caller names the models cleared per level: a level left out does not narrow, so this is never assumed here.
async def load_classification_policy(
    db: AsyncSession, *, derived_model_aliases: Mapping[str, tuple[str, ...]]
) -> ClassificationPolicy:
    from .candidate import current_candidate

    candidate = current_candidate()  # a draft under preview; never set for live traffic
    if candidate is not None:
        return candidate
    from .levels import ensure_level_registry

    await ensure_level_registry(db)  # levels added by another worker's publish
    row = (
        await db.execute(select(SystemConfig).where(SystemConfig.key == POLICY_MATRIX_CONFIG_KEY))
    ).scalar_one_or_none()
    if row is None or not str(row.value or "").strip():
        return replace(DEFAULT_POLICY, derived_model_aliases=derived_model_aliases)
    state, overrides, updated_by = _decoded(str(row.value))
    return ClassificationPolicy(state=state, overrides=overrides, updated_at=row.updated_at, updated_by=updated_by,
                                derived_model_aliases=derived_model_aliases)


# For decisions that do not concern models: the rules clear none, so a model question asked here fails closed.
async def level_rules(db: AsyncSession, level: str) -> LevelRules:
    rules = (await load_classification_policy(db, derived_model_aliases={})).rules_for(level)
    return replace(rules, allowed_model_aliases=())


def encoded_overrides(overrides: Mapping[str, Any], *, updated_by: str) -> str:
    return json.dumps({"overrides": overrides, "updated_by": updated_by}, sort_keys=True)


__all__ = [
    "encoded_overrides",
    "level_rules",
    "load_classification_policy",
]
