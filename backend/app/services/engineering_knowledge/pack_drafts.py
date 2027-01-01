"""Open an Engineering Knowledge Pack draft: claim the pack key, then reuse the caller's own draft or add a version."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ...db.core import ensure_savepoint_transaction
from ...models import EngineeringKnowledgePack, EngineeringKnowledgePackItem, EngineeringKnowledgePackVersion
from ...time_utils import utc_now
from .pack_access import (
    EDITABLE_VERSION_STATUS,
    PackAccessError,
    PackActor,
    bind_to_workspace,
    own_versions,
    refresh_pack_actor,
    require_pack_change,
    require_verified,
)
from .pack_build_request import VERSION_COORDINATES, _slug, build_pack_key
from .pack_seed import seed_pack_sources

# The archive folder of a pack is its key cut at this length: a longer key could share another pack's folder.
MAX_PACK_KEY_LENGTH = 120


@dataclass(frozen=True, slots=True)
class PackDraftRequest:
    pack_name: str
    stack_key: str
    description: str = ""
    source_versions: dict[str, Any] = field(default_factory=dict)
    target_versions: dict[str, Any] = field(default_factory=dict)
    research_sources: list[dict[str, Any]] = field(default_factory=list)

    @property
    def pack_key(self) -> str:
        if set(VERSION_COORDINATES) & (set(self.source_versions) | set(self.target_versions)):
            return build_pack_key(self.source_versions, self.target_versions)
        return _slug(self.pack_name)


async def claim_pack(
    db: AsyncSession, actor: PackActor, new_pack: EngineeringKnowledgePack,
) -> EngineeringKnowledgePack:
    # An existing pack with this key is returned locked, and only to an actor who may change it.
    existing = await _locked_pack(db, new_pack.key)
    if existing is None:
        await ensure_savepoint_transaction(db)
        try:
            async with db.begin_nested():
                db.add(new_pack)
                await db.flush()
                # The insert may have waited for a parallel one; a refusal here takes the new pack back.
                if actor.user_id is not None:
                    require_verified(await refresh_pack_actor(db, actor))
            return new_pack
        except IntegrityError:
            # A parallel request took the key between the read and the insert: its pack is judged like any other.
            existing = await _locked_pack(db, new_pack.key)
            if existing is None:
                raise
    require_pack_change(await refresh_pack_actor(db, actor), existing)
    return existing


async def add_draft_version(
    db: AsyncSession,
    *,
    pack: EngineeringKnowledgePack,
    source_versions: dict[str, Any],
    target_versions: dict[str, Any],
    created_by_user_id: str | None,
    workspace_id: str | None = None,
) -> EngineeringKnowledgePackVersion:
    latest = await db.scalar(
        select(func.max(EngineeringKnowledgePackVersion.version)).where(
            EngineeringKnowledgePackVersion.pack_id == pack.id
        )
    )
    number = int(latest or 0) + 1
    version = EngineeringKnowledgePackVersion(
        id=str(uuid.uuid4()),
        pack_id=pack.id,
        version=number,
        status=EDITABLE_VERSION_STATUS,
        source_versions=source_versions,
        target_versions=target_versions,
        archive_root=f"engineering-knowledge/{pack.key}/v{number}",
        quality_status="pending",
        created_by_user_id=created_by_user_id,
        origin_workspace_id=workspace_id,
    )
    db.add(version)
    await db.flush()
    return version


def discard_quality_result(version: EngineeringKnowledgePackVersion) -> None:
    # The stored result judged the content before this change; a submission has to judge it again.
    version.quality_status = "pending"
    version.quality_report = {}
    version.updated_at = utc_now()


async def open_pack_draft(db: AsyncSession, actor: PackActor, request: PackDraftRequest) -> dict[str, Any]:
    user_id = require_verified(actor)
    pack_key = request.pack_key
    if len(pack_key) > MAX_PACK_KEY_LENGTH:
        raise PackAccessError(
            "pack_key_too_long",
            f"The pack name and versions give a key longer than {MAX_PACK_KEY_LENGTH} characters; shorten them.",
        )
    pack = await claim_pack(db, actor, _new_pack(request, user_id))
    version = await _own_reusable_draft(db, actor, pack, request)
    reused = version is not None
    if reused:
        # Its lock is a second wait, for an edit or a submission of the same draft.
        require_pack_change(await refresh_pack_actor(db, actor), pack)
    if version is None:
        version = await add_draft_version(
            db, pack=pack, source_versions=request.source_versions, target_versions=request.target_versions,
            created_by_user_id=user_id, workspace_id=actor.workspace_id,
        )
    bind_to_workspace(actor, version)
    seeded = await seed_pack_sources(db, pack_version=version, sources=request.research_sources)
    if seeded:
        discard_quality_result(version)
        await db.flush()
    opened = {
        "pack_id": pack.id,
        "pack_key": pack_key,
        "pack_name": request.pack_name,
        "pack_version_id": version.id,
        "version": version.version,
        "status": version.status,
        "seeded_sources": seeded,
    }
    if reused:
        opened |= {"reused_existing_draft": True, "item_count": await _item_count(db, version.id)}
    return opened


def _new_pack(request: PackDraftRequest, user_id: str) -> EngineeringKnowledgePack:
    return EngineeringKnowledgePack(
        id=str(uuid.uuid4()),
        key=request.pack_key,
        name=request.pack_name,
        description=request.description,
        stack_key=request.stack_key,
        retrieval_policy={"default_context_budget_tokens": 12_000},
        resolution_policy={"ask_user_on_ambiguity": True},
        created_by_user_id=user_id,
    )


async def _locked_pack(db: AsyncSession, key: str) -> EngineeringKnowledgePack | None:
    return (
        await db.execute(
            select(EngineeringKnowledgePack)
            .where(EngineeringKnowledgePack.key == key)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    ).scalar_one_or_none()


async def _own_reusable_draft(
    db: AsyncSession, actor: PackActor, pack: EngineeringKnowledgePack, request: PackDraftRequest
) -> EngineeringKnowledgePackVersion | None:
    drafts = (
        await db.execute(
            select(EngineeringKnowledgePackVersion)
            .where(
                EngineeringKnowledgePackVersion.pack_id == pack.id,
                own_versions(actor),
                EngineeringKnowledgePackVersion.status == EDITABLE_VERSION_STATUS,
                EngineeringKnowledgePackVersion.quality_status != "blocked",
            )
            .order_by(
                EngineeringKnowledgePackVersion.updated_at.desc(), EngineeringKnowledgePackVersion.version.desc()
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    ).scalars()
    wanted = _named(request.source_versions), _named(request.target_versions)
    return next(
        (draft for draft in drafts if (_named(draft.source_versions), _named(draft.target_versions)) == wanted), None
    )


def _named(versions: Any) -> dict[str, str]:
    return {str(key): str(value) for key, value in dict(versions or {}).items() if str(value).strip()}


async def _item_count(db: AsyncSession, version_id: str) -> int:
    count = select(func.count(EngineeringKnowledgePackItem.id)).where(
        EngineeringKnowledgePackItem.pack_version_id == version_id
    )
    return int(await db.scalar(count) or 0)


__all__ = [
    "MAX_PACK_KEY_LENGTH",
    "PackDraftRequest",
    "add_draft_version",
    "claim_pack",
    "discard_quality_result",
    "open_pack_draft",
]
