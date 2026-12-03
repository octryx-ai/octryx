"""A bundled route's clearance: the data class an admin picks for a route clears it for that class, and the first
start's route is cleared up to the instance's default classification, audited as the first start."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import AuditLog, LLMModel, LLMProvider, User

FIRST_START_ACTOR = "system:first_start"


async def cleared_as_declared(db: AsyncSession, provider: LLMProvider, alias: str,
                              data_class: str) -> dict[str, dict[str, Any]]:
    from ..model_catalog.alias_mirror import mirror_clearance_into_alias, mirror_into_alias

    # A clearance set in the catalog, or withdrawn there, stays the catalog's, and the alias the form just wrote
    # carries it: admission and the Workspace model picker read the alias.
    cleared: dict[str, dict[str, Any]] = {}
    rows = await db.execute(select(LLMModel).where(LLMModel.provider_id == provider.id, LLMModel.model_id == alias))
    for row in rows.scalars():
        if not row.cleared_up_to and not row.clearance_withdrawn:
            cleared[row.id] = {"before": row.cleared_up_to, "after": data_class}
            row.cleared_up_to = data_class
            mirror_into_alias(provider, row)
        else:
            mirror_clearance_into_alias(provider, row)
    await db.flush()
    return cleared


async def catalog_above(db: AsyncSession, provider: LLMProvider, alias: str, data_class: str) -> str | None:
    from .data_policy.classification import classification_rank

    # The catalog's clearance wins on the alias, so a lower class on the form would be saved and then not hold.
    rows = await db.execute(select(LLMModel.cleared_up_to).where(LLMModel.provider_id == provider.id,
                                                                 LLMModel.model_id == alias))
    asked = classification_rank(data_class) or 0
    return next((level for level in rows.scalars() if level and (classification_rank(level) or 0) > asked), None)


async def first_start_level(db: AsyncSession) -> str | None:
    from ..knowledge.projection.workspace_classification_values import instance_default_for
    from ..model_catalog.default_clearance import cleared_level

    # The first start's model is the platform default: it answers without an admin step, unless no instance default
    # is set.
    return cleared_level((await instance_default_for(db))[0])


async def audit_first_start(db: AsyncSession, alias: str, cleared: dict[str, dict[str, Any]]) -> None:
    from ..model_catalog.default_clearance import AUDIT_ACTION

    # No person made this change; AuditLog needs a user, so it is the platform's first admin, named as the first start.
    admin = (await db.execute(select(User.id).where(User.username == "admin"))).scalar_one_or_none()
    for model_id, change in cleared.items() if admin else ():
        db.add(AuditLog(user_id=admin, action=AUDIT_ACTION, resource_type="model_catalog_model", resource_id=model_id,
                        details={"actor": FIRST_START_ACTOR, "alias": alias, "before": change["before"],
                                 "after": change["after"]}))


__all__ = ["FIRST_START_ACTOR", "audit_first_start", "catalog_above", "cleared_as_declared", "first_start_level"]
