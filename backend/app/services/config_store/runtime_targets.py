"""The active runtime targets in platform order (Runtime → Models → Default & fallback)."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import ControlPlaneConfig, ControlPlaneRuntimeTarget


async def order_targets(db: AsyncSession) -> list[ControlPlaneRuntimeTarget]:
    config = (
        await db.execute(
            select(ControlPlaneConfig).where(ControlPlaneConfig.is_active.is_(True)).order_by(ControlPlaneConfig.created_at)
        )
    ).scalars().first()
    if config is None:
        return []
    return list(
        (
            await db.execute(
                select(ControlPlaneRuntimeTarget)
                .where(ControlPlaneRuntimeTarget.config_id == config.id, ControlPlaneRuntimeTarget.is_active.is_(True))
                .order_by(ControlPlaneRuntimeTarget.priority, ControlPlaneRuntimeTarget.created_at)
            )
        ).scalars().all()
    )


__all__ = ["order_targets"]
