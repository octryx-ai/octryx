"""Where a Workspace's flows may post: Teams channels a person bound from inside the channel, owned by that person,
each with a classification ceiling a Workspace classified above it never posts past."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import AuditLog, FlowPostTarget, User
from ...time_utils import utc_now
from ..data_classification.levels import level_registry
from ..data_policy_contract import normalized_classification
from ..flow_access.authoring import ADMIN_ROLES, workspace_role
from ..flow_post_channels import release_channel
from ..workflow_runs.sources.post_targets import (
    definition_post_errors,
    own_post_targets,
    post_nodes,
    post_target_refusal,
)

DEFAULT_CEILING = "internal"
NOT_FOUND = {"code": "post_target_not_found", "message": "No such place to post."}


async def bind_channel(db: AsyncSession, *, project_id: str, channel_config_id: int | None, reference: str,
                       name: str, owner_user_id: str) -> tuple[FlowPostTarget, bool]:
    target = (await db.execute(select(FlowPostTarget).where(
        FlowPostTarget.project_id == project_id, FlowPostTarget.reference == reference))).scalar_one_or_none()
    if target is not None and target.deleted_at is None:
        return target, False
    if target is None:
        target = FlowPostTarget(project_id=project_id, reference=reference, classification_ceiling=DEFAULT_CEILING)
        db.add(target)
    target.name, target.channel_config_id, target.owner_user_id = name[:200], channel_config_id, owner_user_id
    target.deleted_at = None
    await db.flush()
    db.add(_audit(owner_user_id, target, "bound", channel_config_id=channel_config_id))
    return target, True


def _audit(user_id: str, target: FlowPostTarget, action: str, **details: Any) -> AuditLog:
    return AuditLog(user_id=user_id, action=f"flow_post_target.{action}", resource_type="flow_post_target",
                    resource_id=target.id, project_id=target.project_id, details={"name": target.name, **details})


def _view(target: FlowPostTarget, user: User, role: str) -> dict[str, Any]:
    own = target.owner_user_id == user.id
    return {"id": target.id, "workspace_id": target.project_id, "kind": target.kind, "name": target.name,
            "classification_ceiling": target.classification_ceiling, "own": own,
            "may_remove": own or role in ADMIN_ROLES,
            "created_at": target.created_at.isoformat() if target.created_at else None}


async def list_post_targets(db: AsyncSession, *, user: User, workspace_id: str) -> list[dict[str, Any]]:
    project, role = await workspace_role(db, user, workspace_id)
    rows = (await db.execute(select(FlowPostTarget).where(
        FlowPostTarget.project_id == project.id, FlowPostTarget.deleted_at.is_(None)).order_by(
        FlowPostTarget.name))).scalars()
    return [_view(target, user, role) for target in rows]


async def _visible(db: AsyncSession, user: User, target_id: str) -> tuple[FlowPostTarget, str]:
    target = await db.get(FlowPostTarget, str(target_id or ""))
    if target is None or target.deleted_at is not None:
        raise HTTPException(status_code=404, detail=NOT_FOUND)
    try:
        _project, role = await workspace_role(db, user, target.project_id)
    except HTTPException:
        raise HTTPException(status_code=404, detail=NOT_FOUND) from None
    return target, role


async def remove_post_target(db: AsyncSession, *, user: User, target_id: str) -> None:
    target, role = await _visible(db, user, target_id)
    if target.owner_user_id != user.id and role not in ADMIN_ROLES:
        raise HTTPException(status_code=403, detail={
            "code": "post_target_owner_required",
            "message": "Only the person who bound it or a Workspace admin removes it."})
    target.deleted_at = utc_now()
    db.add(_audit(user.id, target, "removed"))
    await db.commit()


async def set_post_target_ceiling(db: AsyncSession, *, user: User, target_id: str, ceiling: Any) -> dict[str, Any]:
    target, role = await _visible(db, user, target_id)
    if role not in ADMIN_ROLES:
        raise HTTPException(status_code=403, detail={"code": "workspace_admin_required",
                                                     "message": "Only an admin of the Workspace sets this."})
    level = normalized_classification(ceiling)
    if level_registry().rank(level) is None:
        raise HTTPException(status_code=422, detail={"code": "classification_unknown",
                                                     "message": "Name a classification level of this platform."})
    db.add(_audit(user.id, target, "ceiling_changed", previous=target.classification_ceiling, ceiling=level))
    target.classification_ceiling = level
    await db.commit()
    return _view(target, user, role)


__all__ = [
    "DEFAULT_CEILING", "bind_channel", "release_channel", "definition_post_errors", "list_post_targets",
    "own_post_targets", "post_nodes", "post_target_refusal", "remove_post_target", "set_post_target_ceiling",
]
