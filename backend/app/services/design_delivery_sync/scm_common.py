"""Stored connection of an installed delivery source provider."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ..secret import resolve_secret_refs
from ..tool_config import get_tool_config
from .sources import delivery_sources, source_attribute


async def resolved_provider_config(db: AsyncSession, provider: str) -> dict[str, Any]:
    if provider not in delivery_sources():
        raise ValueError("The delivery source provider is not installed")
    entry = await get_tool_config(db, provider, None)
    if entry is None or not entry.is_active:
        return {}
    return await resolve_secret_refs(db, dict(entry.config or {}), tool_name=provider, project_id=None,
                                     purpose="design_delivery.scm_sync")


__getattr__ = source_attribute
