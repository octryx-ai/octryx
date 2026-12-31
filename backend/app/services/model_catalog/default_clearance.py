"""The platform default model works out of the box: cleared for no data class, it is cleared up to the instance's
default classification. Any other model, and a clearance an admin chose, stays an admin's catalog decision."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ...models import LLMModel, LLMProvider
from ..model_gateway.data_policy.classification import classification_rank
from .clearance import CLEARANCE_LEVELS

AUDIT_ACTION = "admin.model_catalog.default_cleared"


def cleared_level(instance_default: str | None) -> str | None:
    # No instance default ("none") clears nothing. One above what a model can be cleared for (Secret) gives the
    # highest model level below it.
    if not instance_default:
        return None
    wanted = classification_rank(instance_default)
    fitting = [level for level in CLEARANCE_LEVELS if (classification_rank(level) or 0) <= (wanted or 0)]
    return fitting[-1] if fitting else None


def _within_declared(level: str | None, entry: Any) -> str | None:
    # A gateway alias that declares its own class is never cleared above it: that is the gateway admin's limit.
    declared = str(entry.get("data_policy_class") or "").strip().lower() if isinstance(entry, dict) else ""
    if level is None or declared not in CLEARANCE_LEVELS:
        return level
    return declared if (classification_rank(declared) or 0) < (classification_rank(level) or 0) else level


async def clear_default_model(db: AsyncSession, provider: LLMProvider, model: LLMModel, *,
                              instance_default: str | None, actor_id: str | None) -> LLMModel | None:
    from app.services.audit_trail.config_changes import record_admin_config_audit

    from .alias_mirror import alias_entries, mirror_into_alias
    from .update import AUDIT_RESOURCE
    from .views import is_gateway

    if not model.is_active or model.cleared_up_to or model.clearance_withdrawn:
        return None
    level = cleared_level(instance_default)
    if is_gateway(provider):
        level = _within_declared(level, alias_entries(provider).get(model.model_id))
    if level is None:
        return None
    model.cleared_up_to = level
    if is_gateway(provider):
        mirror_into_alias(provider, model)
    record_admin_config_audit(db, actor_user_id=actor_id, action=AUDIT_ACTION, resource_type=AUDIT_RESOURCE,
                              resource_id=model.id, project_id=None, before={"cleared_up_to": None},
                              after={"cleared_up_to": level}, details={"catalog_key": model.catalog_key,
                                                                       "reason": "platform_default"})
    await db.flush()
    return model


__all__ = ["AUDIT_ACTION", "clear_default_model", "cleared_level"]
