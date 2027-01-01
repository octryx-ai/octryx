"""Reads the published custom policy set; drafting, review and publishing belong to ``policy_engine``."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import PolicySetVersion
from ...models.runtime.governed_revision import REVISION_STATE_PUBLISHED


async def published(db: AsyncSession) -> PolicySetVersion | None:
    # The one published version; more than one is an error the administration must see.
    stmt = select(PolicySetVersion).where(PolicySetVersion.state == REVISION_STATE_PUBLISHED)
    return (await db.execute(stmt)).scalar_one_or_none()


async def published_version(db: AsyncSession) -> PolicySetVersion | None:
    # The newest published version: a live decision must not fail on a second one.
    stmt = select(PolicySetVersion).where(PolicySetVersion.state == REVISION_STATE_PUBLISHED)
    return (await db.execute(stmt.order_by(PolicySetVersion.version.desc()).limit(1))).scalar_one_or_none()


__all__ = ["published", "published_version"]
