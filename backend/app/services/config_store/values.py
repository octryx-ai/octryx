"""Reading and writing one stored SystemConfig value."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import SystemConfig


async def get_system_config_value(db: AsyncSession, key: str, *, preserve_empty: bool = False) -> str | None:
    row = (await db.execute(select(SystemConfig).where(SystemConfig.key == key))).scalar_one_or_none()
    if row is None:
        return None
    value = str(row.value or "").strip()
    return value if preserve_empty else value or None


async def set_system_config_value(
    db: AsyncSession,
    *,
    key: str,
    value: str | None,
    description: str | None = None,
    updated_by: str | None = None,
) -> SystemConfig | None:
    row = (await db.execute(select(SystemConfig).where(SystemConfig.key == key))).scalar_one_or_none()
    normalized = str(value or "").strip()
    if not normalized:
        if row is not None:
            await db.delete(row)
            await db.flush()
        return None
    if row is None:
        row = SystemConfig(key=key, value=normalized, description=description)
        db.add(row)
    else:
        row.value = normalized
        if description is not None:
            row.description = description
    await db.flush()
    return row


__all__ = ["get_system_config_value", "set_system_config_value"]
