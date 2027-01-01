"""Read and write the classification policy matrix for the admin API."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ...models import AuditLog
from ..config_store.values import set_system_config_value
from .levels import level_registry
from .policy_matrix import encoded_overrides
from .policy_rules import (
    CONNECTOR_ACCESS,
    CONNECTOR_FAMILIES,
    DERIVED_RULE_KEYS,
    POLICY_MATRIX_CONFIG_KEY,
    RULE_KEYS,
    ClassificationPolicy,
    default_rules,
)
from .policy_validation import normalize_policy_levels

POLICY_MATRIX_AUDIT_ACTION = "admin.data_classification.policy_updated"
_DESCRIPTION = "Classification policy matrix: rules per data classification level that differ from the defaults."


def _level_info(level: str) -> dict[str, Any]:
    found = level_registry().get(level)
    if found is None:
        return {}
    return {"label": found.label, "color": found.color, "description": found.description,
            "models_allowed": found.models_allowed, "builtin": found.builtin}


def policy_payload(policy: ClassificationPolicy, *, can_edit: bool, model_aliases: list[str]) -> dict[str, Any]:
    return {
        "state": policy.state,
        "levels": [
            {"level": level, "rank": level_registry().rank(level), "rules": rules.to_dict(), **_level_info(level)}
            for level, rules in policy.levels().items()
        ],
        "defaults": {level: default_rules(level).to_dict() for level in level_registry().order},
        "rule_keys": list(RULE_KEYS),
        "connector_families": list(CONNECTOR_FAMILIES),
        "connector_access_values": list(CONNECTOR_ACCESS),
        "model_aliases": model_aliases,
        # Read-only rules derived from the Model catalog clearance (the editor links there).
        "derived_rules": sorted(DERIVED_RULE_KEYS),
        "updated_at": policy.updated_at.isoformat() if policy.updated_at else None,
        "updated_by": policy.updated_by,
        "can_edit": can_edit,
    }


def _changes(before: ClassificationPolicy, after: ClassificationPolicy) -> list[dict[str, Any]]:
    changes: list[dict[str, Any]] = []
    for level in level_registry().order:
        old, new = before.rules_for(level).to_dict(), after.rules_for(level).to_dict()
        changes.extend(
            {"level": level, "rule": key, "before": old[key], "after": new[key]}
            for key in RULE_KEYS
            if old[key] != new[key]
        )
    return changes


async def set_classification_policy(
    db: AsyncSession,
    *,
    levels: Any,
    actor_id: str,
    read_policy: Callable[[AsyncSession], Awaitable[ClassificationPolicy]],
) -> ClassificationPolicy:
    overrides = normalize_policy_levels(levels)
    before = await read_policy(db)
    await set_system_config_value(
        db,
        key=POLICY_MATRIX_CONFIG_KEY,
        value=encoded_overrides(overrides, updated_by=actor_id) if overrides else None,
        description=_DESCRIPTION,
    )
    after = await read_policy(db)
    db.add(
        AuditLog(
            user_id=actor_id,
            action=POLICY_MATRIX_AUDIT_ACTION,
            resource_type="system_config",
            resource_id=POLICY_MATRIX_CONFIG_KEY,
            details={"previous_state": before.state, "state": after.state, "changes": _changes(before, after)},
        )
    )
    await db.flush()
    return after


__all__ = ["POLICY_MATRIX_AUDIT_ACTION", "policy_payload","set_classification_policy"]
