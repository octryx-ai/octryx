"""What a platform admin sees of the packs: everything but the unpublished versions other people keep in a private
Workspace. A submission hands such a version to the review."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException
from sqlalchemy import ColumnElement, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ....models import (
    EngineeringKnowledgePack,
    EngineeringKnowledgePackBuildRun,
    EngineeringKnowledgePackItem,
    EngineeringKnowledgePackVersion,
)
from ...access_control import user_is_admin
from ...engineering_knowledge.pack_access import PackActor, refresh_pack_actor, resolve_pack_actor, visible_versions
from ...workspace_access.access_decision import active_identity


async def reviewing_actor(db: AsyncSession, admin_id: str) -> PackActor:
    # Read anew every time: a Workspace may have become private while the request waited for a lock.
    return await refresh_pack_actor(db, await resolve_pack_actor(db, admin_id))


async def require_active_admin(db: AsyncSession, admin_id: str) -> None:
    # Asked after the last lock: the account or the admin right may have ended while the request waited.
    if not await active_identity(db, admin_id) or not await user_is_admin(db, admin_id):
        raise HTTPException(status_code=403, detail="Admin role required")


async def require_reviewable_version(db: AsyncSession, *, version_id: str, admin_id: str) -> None:
    # A version the admin may not see answers like an unknown one.
    visible = select(EngineeringKnowledgePackVersion.id).where(
        EngineeringKnowledgePackVersion.id == version_id, visible_versions(await reviewing_actor(db, admin_id))
    )
    if await db.scalar(visible) is None:
        raise HTTPException(status_code=404, detail="Engineering Knowledge Pack version not found")


def reviewable_packs(actor: PackActor) -> ColumnElement[bool]:
    # A pack is known through its versions; one that has none hides nothing.
    versions = EngineeringKnowledgePack.versions
    return versions.any(visible_versions(actor)) | ~versions.any()


def reviewable_build_runs(actor: PackActor) -> ColumnElement[bool]:
    # A run that made no version records no Workspace it could belong to.
    run = EngineeringKnowledgePackBuildRun
    return run.pack_version_id.is_(None) | run.pack_version.has(visible_versions(actor))


def pack_load_options(actor: PackActor | None = None) -> tuple[Any, ...]:
    # With an actor, pack.versions holds only what that actor sees: never delete a pack loaded that way.
    versions = EngineeringKnowledgePack.versions
    loaded = selectinload(versions if actor is None else versions.and_(visible_versions(actor)))
    return (
        loaded.selectinload(EngineeringKnowledgePackVersion.sources),
        loaded.selectinload(EngineeringKnowledgePackVersion.items).selectinload(EngineeringKnowledgePackItem.source),
        loaded.selectinload(EngineeringKnowledgePackVersion.assignments),
    )


__all__ = [
    "pack_load_options",
    "require_active_admin",
    "require_reviewable_version",
    "reviewable_build_runs",
    "reviewable_packs",
    "reviewing_actor",
]
