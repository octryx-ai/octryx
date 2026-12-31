"""Whether the stored setting lets people generate a flow on their own seat."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from ..config_contracts.seat_generation import CONFIG_KEY, shown_value
from .values import get_system_config_value


async def seat_generation_allowed(db: AsyncSession) -> bool:
    return shown_value(await get_system_config_value(db, CONFIG_KEY))


__all__ = ["seat_generation_allowed"]
