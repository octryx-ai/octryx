"""Find the pack version a caller names by version id, pack id, pack key or target alias such as ``java-25``."""

from __future__ import annotations

import re
from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import EngineeringKnowledgePack, EngineeringKnowledgePackVersion
from .pack_access import (
    EDITABLE_VERSION_STATUS,
    PackAccessError,
    PackActor,
    own_versions,
    require_verified,
    version_not_found,
    visible_versions,
)

_TARGET_ALIAS = re.compile(r"(?P<stack>[a-z][a-z0-9_-]*)-(?P<target>[0-9][a-z0-9._-]*)")
_OPEN_STATUSES = ("draft", "pending_review")
_NEWEST_FIRST = (EngineeringKnowledgePackVersion.updated_at.desc(), EngineeringKnowledgePackVersion.version.desc())


async def find_visible_version_id(db: AsyncSession, actor: PackActor, identifier: str) -> str:
    # The best visible match for identifier, the caller's own newest open version without one, else empty.
    versions = await _named_versions(db, actor, identifier) if identifier else await _own_open_versions(db, actor)
    return str(versions[0].id) if versions else ""


async def find_draft_version_id(db: AsyncSession, actor: PackActor, identifier: str) -> str:
    # The one version a change names; several matching drafts are refused instead of guessed.
    require_verified(actor)
    versions = await _named_versions(db, actor, identifier)
    drafts = [version for version in versions if version.status == EDITABLE_VERSION_STATUS]
    if len(drafts) > 1:
        raise PackAccessError(
            "pack_version_ambiguous",
            f"{identifier} matches several drafts; pass one pack_version_id: "
            + ", ".join(str(version.id) for version in drafts[:5]),
            state="needs_clarification",
        )
    if not versions:
        raise version_not_found(identifier)
    return str((drafts or versions)[0].id)


async def _own_open_versions(db: AsyncSession, actor: PackActor) -> Sequence[EngineeringKnowledgePackVersion]:
    return (
        await db.execute(
            select(EngineeringKnowledgePackVersion)
            .where(own_versions(actor), EngineeringKnowledgePackVersion.status.in_(_OPEN_STATUSES))
            .order_by(*_NEWEST_FIRST)
            .limit(1)
        )
    ).scalars().all()


async def _named_versions(
    db: AsyncSession, actor: PackActor, identifier: str
) -> Sequence[EngineeringKnowledgePackVersion]:
    visible = (
        select(EngineeringKnowledgePackVersion)
        .join(EngineeringKnowledgePack, EngineeringKnowledgePack.id == EngineeringKnowledgePackVersion.pack_id)
        .where(visible_versions(actor))
    )
    for named in (
        EngineeringKnowledgePackVersion.id == identifier,
        (EngineeringKnowledgePack.id == identifier) | (EngineeringKnowledgePack.key == identifier),
    ):
        found = (await db.execute(visible.where(named).order_by(*_NEWEST_FIRST))).scalars().all()
        if found:
            return found
    alias = _TARGET_ALIAS.fullmatch(identifier.lower())
    if alias is None:
        return []
    stack_key, target = alias.group("stack"), alias.group("target")
    candidates = (
        await db.execute(
            visible.where(
                EngineeringKnowledgePack.stack_key.in_([stack_key, f"{stack_key}-spring"]),
                EngineeringKnowledgePackVersion.status.in_([*_OPEN_STATUSES, "published"]),
            ).order_by(EngineeringKnowledgePackVersion.status.asc(), *_NEWEST_FIRST)
        )
    ).scalars().all()
    return [
        version for version in candidates
        if str(dict(version.target_versions or {}).get(stack_key) or "").lower() == target
    ]


__all__ = ["find_draft_version_id", "find_visible_version_id"]
