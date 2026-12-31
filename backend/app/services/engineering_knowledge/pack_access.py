"""Who may see and change an Engineering Knowledge Pack: published versions are platform-wide, everything else belongs
to its verified creator, inside the Workspace it was drafted in, and to platform admins."""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass, replace
from typing import Any

from sqlalchemy import ColumnElement, false, select, true
from sqlalchemy.ext.asyncio import AsyncSession

from ...data_viewer import current_viewer
from ...models import EngineeringKnowledgePack, EngineeringKnowledgePackVersion, User
from ...orm.read_filter import forget_hidden_workspaces, hidden_workspace_ids
from ..access_control import user_is_admin

EDITABLE_VERSION_STATUS = "draft"
SUBMITTED_VERSION_STATUS = "pending_review"
PUBLISHED_VERSION_STATUS = "published"
ACTIVE_PACK_LIFECYCLE = "active"


@dataclass(frozen=True, slots=True)
class PackActor:
    user_id: str | None = None
    is_admin: bool = False
    # The Workspace the call runs in.
    workspace_id: str | None = None
    # The caller's key or grant is bound to Workspaces: drafts whose Workspace was never recorded are hidden from it.
    workspace_bound: bool = False
    # Other people's private Workspaces, which the platform admin right does not open.
    hidden_workspaces: tuple[str, ...] = ()


UNVERIFIED_ACTOR = PackActor()


class PackAccessError(Exception):
    def __init__(self, reason: str, message: str, *, state: str = "denied") -> None:
        super().__init__(message)
        self.reason = reason
        self.state = state

    def as_payload(self) -> dict[str, Any]:
        return {"error": str(self), "state": self.state, "reason": self.reason}


async def resolve_pack_actor(
    db: AsyncSession, user_id: str | None, *, workspace_id: str | None = None,
    bound_workspace_ids: Collection[str] = (),
) -> PackActor:
    # bound_workspace_ids: the Workspaces the caller's grant is limited to; empty for a grant without a limit.
    # The database decides, never the role names a tool context carries.
    if not user_id or await db.scalar(select(User.is_active).where(User.id == user_id)) is not True:
        return UNVERIFIED_ACTOR
    person = str(user_id)
    # A pack lies outside every Workspace, so a key or grant bound to some does not carry the platform admin right.
    key_workspace = getattr(current_viewer(), "workspace_id", None)
    limits = [limit for limit in ((key_workspace,) if key_workspace else (), bound_workspace_ids) if limit]
    is_admin = not limits and await user_is_admin(db, person)
    hidden = await db.run_sync(lambda session: hidden_workspace_ids(session, person)) if is_admin else ()
    return PackActor(
        person,
        is_admin=is_admin,
        workspace_id=workspace_id if all(workspace_id in limit for limit in limits) else None,
        workspace_bound=bool(limits),
        hidden_workspaces=hidden,
    )


async def refresh_pack_actor(db: AsyncSession, actor: PackActor) -> PackActor:
    # A lock wait can outlast the account, the admin right or a Workspace's openness. Rights only shrink here.
    if actor.user_id is None:
        return actor
    await db.run_sync(forget_hidden_workspaces)
    today = await resolve_pack_actor(db, actor.user_id, workspace_id=actor.workspace_id)
    return replace(
        today,
        is_admin=actor.is_admin and today.is_admin,
        workspace_bound=actor.workspace_bound or today.workspace_bound,
    )


def own_versions(actor: PackActor) -> ColumnElement[bool]:
    # What actor drafted in the Workspace of this call, and older drafts whose Workspace was never recorded.
    if actor.user_id is None:
        return false()
    origin = EngineeringKnowledgePackVersion.origin_workspace_id
    here = origin == actor.workspace_id if actor.workspace_id else false()
    if not actor.workspace_bound:
        here = here | origin.is_(None)
    return (EngineeringKnowledgePackVersion.created_by_user_id == actor.user_id) & here


def visible_versions(actor: PackActor) -> ColumnElement[bool]:
    status, origin = EngineeringKnowledgePackVersion.status, EngineeringKnowledgePackVersion.origin_workspace_id
    if actor.is_admin:
        if not actor.hidden_workspaces:
            return true()
        # A submission hands the version to the platform-wide review; until then a private Workspace keeps it.
        reviewed = status.in_((SUBMITTED_VERSION_STATUS, PUBLISHED_VERSION_STATUS))
        return reviewed | origin.is_(None) | origin.not_in(actor.hidden_workspaces)
    return (status == PUBLISHED_VERSION_STATUS) | own_versions(actor)


def bind_to_workspace(actor: PackActor, version: EngineeringKnowledgePackVersion) -> None:
    # The first change of an older draft puts content of this Workspace into it: from then on it stays here.
    if version.origin_workspace_id is None and version.created_by_user_id == actor.user_id:
        version.origin_workspace_id = actor.workspace_id


def require_verified(actor: PackActor) -> str:
    if actor.user_id is None:
        raise PackAccessError("identity_not_verified", "Engineering Knowledge Packs are changed by a signed-in person.")
    return actor.user_id


def require_pack_change(actor: PackActor, pack: EngineeringKnowledgePack) -> None:
    user_id = require_verified(actor)
    # A pack without a recorded creator belongs to nobody a request could name: only an admin changes it.
    if not actor.is_admin and pack.created_by_user_id != user_id:
        raise PackAccessError(
            "pack_not_owned",
            f"The pack key {pack.key} belongs to a pack you did not create; ask a platform admin to change it.",
        )
    if not pack.is_active or pack.lifecycle_status != ACTIVE_PACK_LIFECYCLE:
        raise PackAccessError("pack_not_active", f"The pack {pack.key} is not active and takes no changes.")


def version_not_found(identifier: str) -> PackAccessError:
    return PackAccessError("pack_version_not_found", f"Pack version not found: {identifier}", state="not_found")


async def lock_editable_version(
    db: AsyncSession, actor: PackActor, version_id: str
) -> tuple[EngineeringKnowledgePack, EngineeringKnowledgePackVersion]:
    # The draft actor may change, locked until the transaction ends so no submission or review overtakes it.
    require_verified(actor)
    version = (
        await db.execute(
            select(EngineeringKnowledgePackVersion)
            .where(EngineeringKnowledgePackVersion.id == version_id, visible_versions(actor))
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    ).scalar_one_or_none()
    if version is None:
        raise version_not_found(version_id)
    actor = await refresh_pack_actor(db, actor)
    require_verified(actor)
    still_visible = await db.scalar(
        select(EngineeringKnowledgePackVersion.id).where(
            EngineeringKnowledgePackVersion.id == version_id, visible_versions(actor)
        )
    )
    pack = await db.get(EngineeringKnowledgePack, version.pack_id, populate_existing=True)
    if still_visible is None or pack is None:
        raise version_not_found(version_id)
    if version.status != EDITABLE_VERSION_STATUS:
        raise PackAccessError(
            "pack_version_not_editable",
            f"Only draft versions can be changed or submitted (current status={version.status}); "
            "create a new draft instead.",
        )
    # Seeing an unpublished version already proves its creator or an admin; the pack around it is checked as well.
    require_pack_change(actor, pack)
    return pack, version


__all__ = [
    "EDITABLE_VERSION_STATUS",
    "UNVERIFIED_ACTOR",
    "PackAccessError",
    "PackActor",
    "bind_to_workspace",
    "lock_editable_version",
    "own_versions",
    "refresh_pack_actor",
    "require_pack_change",
    "require_verified",
    "resolve_pack_actor",
    "version_not_found",
    "visible_versions",
]
