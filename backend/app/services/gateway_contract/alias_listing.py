"""Configured alias clearances used by policy and classification views."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import LLMProvider
from .driver import LITELLM_GATEWAY_DRIVER


async def gateway_aliases(db: AsyncSession) -> list[tuple[str, str]]:
    from app.services.gateway_contract.alias_catalog import admitted_alias_entries

    rows = (
        await db.execute(
            select(LLMProvider.config_json).where(
                LLMProvider.is_active.is_(True), LLMProvider.driver == LITELLM_GATEWAY_DRIVER
            )
        )
    ).scalars()
    entries = {(entry.alias, entry.data_policy_class) for config in rows for entry in admitted_alias_entries(config)}
    return sorted(entries)
