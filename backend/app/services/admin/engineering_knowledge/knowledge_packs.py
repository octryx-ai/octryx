"""Engineering Knowledge packs and the build runs that draft them."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import HTTPException
from sqlalchemy import delete, func, not_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ....models import (
    EngineeringKnowledgePack,
    EngineeringKnowledgePackAssignment,
    EngineeringKnowledgePackBuildRun,
    EngineeringKnowledgePackVersion,
)
from ...engineering_knowledge import (
    build_engineering_knowledge_pack_draft,
    deactivate_engineering_knowledge_retrieval_index,
    pack_build_request_from_fields,
)
from ...engineering_knowledge.pack_access import visible_versions
from ._admin_engineering_knowledge_common import _pagination
from ._admin_engineering_knowledge_serialization import as_dict, serialize_build_run, serialize_pack
from ._admin_engineering_knowledge_visibility import (
    pack_load_options,
    require_active_admin,
    reviewable_build_runs,
    reviewable_packs,
    reviewing_actor,
)

__all__ = [
    "create_engineering_knowledge_build_run",
    "delete_engineering_knowledge_pack",
    "get_engineering_knowledge_build_run",
    "get_engineering_knowledge_pack",
    "list_engineering_knowledge_build_runs",
    "list_engineering_knowledge_packs",
]


async def list_engineering_knowledge_packs(
    db: AsyncSession,
    *,
    admin_id: str,
    stack_key: str = "",
    limit: int = 50,
    offset: int = 0,
) -> dict[str, Any]:
    safe_limit, safe_offset = _pagination(limit, offset)
    actor = await reviewing_actor(db, admin_id)
    stmt = select(EngineeringKnowledgePack).where(reviewable_packs(actor))
    count_stmt = select(func.count()).select_from(EngineeringKnowledgePack).where(reviewable_packs(actor))
    if stack_key:
        stmt = stmt.where(EngineeringKnowledgePack.stack_key == stack_key)
        count_stmt = count_stmt.where(EngineeringKnowledgePack.stack_key == stack_key)
    total = int((await db.execute(count_stmt)).scalar_one() or 0)
    packs = (
        (
            await db.execute(
                stmt.options(*pack_load_options(actor))
                .order_by(EngineeringKnowledgePack.stack_key.asc(), EngineeringKnowledgePack.key.asc())
                .limit(safe_limit)
                .offset(safe_offset)
                .execution_options(populate_existing=True)
            )
        )
        .scalars()
        .unique()
        .all()
    )
    return {
        "packs": [serialize_pack(pack, include_details=False) for pack in packs],
        "total": total,
        "limit": safe_limit,
        "offset": safe_offset,
        "hasMore": safe_offset + len(packs) < total,
    }


async def _find_pack(
    db: AsyncSession, pack_id: str, *conditions: Any, options: tuple[Any, ...]
) -> EngineeringKnowledgePack:
    for name in (EngineeringKnowledgePack.id, EngineeringKnowledgePack.key):
        pack = (
            await db.execute(
                select(EngineeringKnowledgePack)
                .options(*options)
                .where(name == pack_id, *conditions)
                .execution_options(populate_existing=True)
            )
        ).scalar_one_or_none()
        if pack is not None:
            return pack
    raise HTTPException(status_code=404, detail="Engineering Knowledge Pack not found")


async def get_engineering_knowledge_pack(db: AsyncSession, *, pack_id: str, admin_id: str) -> dict[str, Any]:
    actor = await reviewing_actor(db, admin_id)
    pack = await _find_pack(db, pack_id, reviewable_packs(actor), options=pack_load_options(actor))
    return serialize_pack(pack, include_details=True)


async def _pack_to_delete(db: AsyncSession, *, pack_id: str, admin_id: str) -> EngineeringKnowledgePack:
    # The pack lock keeps new versions out: a new version claims its pack first. It is the weaker FOR NO KEY UPDATE, so
    # a publication that holds its version can still insert index rows referring to the pack.
    named = or_(EngineeringKnowledgePack.id == pack_id, EngineeringKnowledgePack.key == pack_id)
    locked = await db.scalars(select(EngineeringKnowledgePack.id).where(named).with_for_update(key_share=True))
    # The version locks wait for every open edit, submission, decision and assignment: the checks below see its result.
    version = EngineeringKnowledgePackVersion
    await db.execute(
        select(version.id).where(version.pack_id.in_(locked.all())).order_by(version.id).with_for_update()
    )
    await require_active_admin(db, admin_id)
    actor = await reviewing_actor(db, admin_id)
    pack = await _find_pack(db, pack_id, reviewable_packs(actor), options=pack_load_options())
    hidden = select(EngineeringKnowledgePackVersion.id).where(
        EngineeringKnowledgePackVersion.pack_id == pack.id, not_(visible_versions(actor))
    )
    if await db.scalar(hidden.limit(1)) is not None:
        raise HTTPException(
            status_code=409,
            detail="Engineering Knowledge Pack holds unpublished versions of other people and cannot be deleted",
        )
    return pack


async def _delete_unseen_assignments(db: AsyncSession, pack: EngineeringKnowledgePack) -> bool:
    # A Workspace that became private after its assignment hides that row from the loaded pack and from the ORM's
    # cascade. This table-level delete reaches it and returns only its status: whether an active one was among them.
    table = EngineeringKnowledgePackAssignment.__table__
    loaded = [assignment.id for version in pack.versions for assignment in version.assignments]
    deleted = await db.scalars(
        delete(table)
        .where(table.c.pack_version_id.in_([version.id for version in pack.versions]), table.c.id.not_in(loaded))
        .returning(table.c.assignment_status)
    )
    return "active" in deleted.all()


async def delete_engineering_knowledge_pack(db: AsyncSession, *, pack_id: str, admin_id: str) -> dict[str, Any]:
    pack = await _pack_to_delete(db, pack_id=pack_id, admin_id=admin_id)
    assigned = any(
        assignment.assignment_status == "active" for version in pack.versions for assignment in version.assignments
    )
    if assigned or await _delete_unseen_assignments(db, pack):
        # Brings the unseen assignments back. The answer is the same for a seen and an unseen one.
        await db.rollback()
        raise HTTPException(
            status_code=400,
            detail="Engineering Knowledge Pack has active assignments and cannot be deleted",
        )

    deleted = {"id": pack.id, "key": pack.key, "deleted_by_user_id": admin_id}
    # The index rows refer to the pack, its versions and its sources, and no cascade removes them.
    for version in pack.versions:
        await deactivate_engineering_knowledge_retrieval_index(db, pack_version_id=version.id)
    await db.delete(pack)
    await db.commit()
    return {**deleted, "deleted": True}


async def list_engineering_knowledge_build_runs(
    db: AsyncSession,
    *,
    admin_id: str,
    status: str = "",
    limit: int = 50,
    offset: int = 0,
) -> dict[str, Any]:
    safe_limit, safe_offset = _pagination(limit, offset)
    reviewable = reviewable_build_runs(await reviewing_actor(db, admin_id))
    stmt = select(EngineeringKnowledgePackBuildRun).where(reviewable)
    count_stmt = select(func.count()).select_from(EngineeringKnowledgePackBuildRun).where(reviewable)
    if status:
        stmt = stmt.where(EngineeringKnowledgePackBuildRun.status == status)
        count_stmt = count_stmt.where(EngineeringKnowledgePackBuildRun.status == status)
    total = int((await db.execute(count_stmt)).scalar_one() or 0)
    runs = (
        (
            await db.execute(
                stmt.options(
                    selectinload(EngineeringKnowledgePackBuildRun.pack),
                    selectinload(EngineeringKnowledgePackBuildRun.pack_version),
                )
                .order_by(EngineeringKnowledgePackBuildRun.started_at.desc())
                .limit(safe_limit)
                .offset(safe_offset)
            )
        )
        .scalars()
        .all()
    )
    return {
        "build_runs": [serialize_build_run(run) for run in runs],
        "total": total,
        "limit": safe_limit,
        "offset": safe_offset,
        "hasMore": safe_offset + len(runs) < total,
    }


async def create_engineering_knowledge_build_run(
    db: AsyncSession,
    *,
    admin_id: str,
    payload: dict[str, Any],
    archive_base_path: Path,
    source_root: Path,
) -> dict[str, Any]:
    # source_root holds the local files an override may name; the archive is where every reader looks for evidence.
    request = pack_build_request_from_fields(
        payload,
        source_policy=as_dict(payload.get("source_policy")),
        freshness_policy=as_dict(payload.get("freshness_policy")),
        publish_policy=as_dict(payload.get("publish_policy")),
    )
    if not request.is_pack_build_request:
        raise HTTPException(status_code=422, detail="target_versions are required")
    result = await build_engineering_knowledge_pack_draft(
        db,
        request=request,
        trigger="admin_api",
        archive_base_path=archive_base_path,
        source_overrides=as_dict(payload.get("source_overrides")),
        allowed_roots=[source_root],
        allow_network=bool(payload.get("allow_network")),
        created_by_user_id=admin_id,
        max_download_bytes=int(payload.get("max_download_bytes") or 50 * 1024 * 1024),
    )
    await db.commit()
    return await get_engineering_knowledge_build_run(db, build_run_id=result.build_run.id, admin_id=admin_id)


async def get_engineering_knowledge_build_run(
    db: AsyncSession, *, build_run_id: str, admin_id: str
) -> dict[str, Any]:
    actor = await reviewing_actor(db, admin_id)
    run = (
        await db.execute(
            select(EngineeringKnowledgePackBuildRun)
            .options(
                selectinload(EngineeringKnowledgePackBuildRun.pack),
                selectinload(EngineeringKnowledgePackBuildRun.pack_version),
            )
            .where(EngineeringKnowledgePackBuildRun.id == build_run_id, reviewable_build_runs(actor))
        )
    ).scalar_one_or_none()
    if run is None:
        raise HTTPException(status_code=404, detail="Engineering Knowledge Pack build run not found")
    return serialize_build_run(run)
