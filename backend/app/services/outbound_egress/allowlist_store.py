"""The stored row of the private-host allowlist: egress reads its own key without the general configuration service."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import SystemConfig

PRIVATE_HOST_ALLOWLIST_KEY = "egress.private_host_allowlist"
_DESCRIPTION = "Admin-governed private host:port allowlist per on-prem connection type."


async def _stored_row(db: AsyncSession) -> SystemConfig | None:
    query = select(SystemConfig).where(SystemConfig.key == PRIVATE_HOST_ALLOWLIST_KEY)
    return (await db.execute(query)).scalar_one_or_none()


async def read_stored_allowlist(db: AsyncSession) -> str | None:
    row = await _stored_row(db)
    return (str(row.value or "").strip() or None) if row is not None else None


async def write_stored_allowlist(db: AsyncSession, value: str | None) -> None:
    # No value removes the row. Flushes only; the caller commits it together with the audit event.
    row = await _stored_row(db)
    if value is None:
        if row is not None:
            await db.delete(row)
    elif row is None:
        db.add(SystemConfig(key=PRIVATE_HOST_ALLOWLIST_KEY, value=value, description=_DESCRIPTION))
    else:
        row.value = value
        row.description = _DESCRIPTION
    await db.flush()


__all__ = ["PRIVATE_HOST_ALLOWLIST_KEY", "read_stored_allowlist", "write_stored_allowlist"]
