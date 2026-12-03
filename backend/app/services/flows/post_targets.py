"""Where a Workspace's flows may post: Teams channels a person bound from inside the channel, owned by that person,
each with a classification ceiling a Workspace classified above it never posts past."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import AuditLog, FlowPostTarget, Project, User
from ...time_utils import utc_now
from ..model_gateway.data_policy.classification import (
    DATA_POLICY_CONFIG_KEY,
    classification_rank,
    normalized_classification,
    resolve_data_classification,
)
from ..workflow_runs.platform.catalog import CHANNEL_POST
from .authoring import ADMIN_ROLES, workspace_role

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


async def release_channel(db: AsyncSession, channel_config_id: int) -> None:
    # The bot behind these places is gone: they take no more posts, and nothing holds the removed config.
    await db.execute(update(FlowPostTarget).where(FlowPostTarget.channel_config_id == channel_config_id,
                                                  FlowPostTarget.deleted_at.is_(None)).values(deleted_at=utc_now()))
    await db.execute(update(FlowPostTarget).where(FlowPostTarget.channel_config_id == channel_config_id)
                     .values(channel_config_id=None))


def _audit(user_id: str, target: FlowPostTarget, action: str, **details: Any) -> AuditLog:
    return AuditLog(user_id=user_id, action=f"flow_post_target.{action}", resource_type="flow_post_target",
                    resource_id=target.id, project_id=target.project_id, details={"name": target.name, **details})


async def _live(db: AsyncSession, target_id: str, workspace_id: str | None) -> FlowPostTarget | None:
    target = await db.get(FlowPostTarget, str(target_id or ""))
    if target is None or target.deleted_at is not None or target.project_id != workspace_id:
        return None
    return target


async def own_post_targets(db: AsyncSession, user_id: str, workspace_id: str | None) -> frozenset[str]:
    rows = await db.execute(select(FlowPostTarget.id).where(
        FlowPostTarget.project_id == workspace_id, FlowPostTarget.owner_user_id == user_id,
        FlowPostTarget.deleted_at.is_(None)))
    return frozenset(rows.scalars())


def _workspace_classification(project: Project | None) -> str:
    policy = dict(project.config or {}).get(DATA_POLICY_CONFIG_KEY) if project is not None else None
    return resolve_data_classification(project_data_policy=policy).classification


async def post_target_refusal(db: AsyncSession, target_id: Any, workspace_id: str | None) -> dict[str, str] | None:
    target = await _live(db, str(target_id or ""), workspace_id)
    if target is None:
        return {"code": "post_target_unknown",
                "message": "The place to post is not bound to this Workspace (or was removed)."}
    level = _workspace_classification(await db.get(Project, workspace_id))
    if not level:
        return {"code": "workspace_classification_missing",
                "message": "The Workspace has no data classification, so nothing is posted from it. A Workspace "
                           "admin sets it in the Workspace's settings."}
    rank, ceiling = classification_rank(level), classification_rank(target.classification_ceiling)
    if rank is None or ceiling is None or rank > ceiling:
        return {"code": "post_target_above_ceiling",
                "message": f"The Workspace's data is {level or 'not classified'}; {target.name} takes data up to "
                           f"{target.classification_ceiling} only."}
    return None


def post_nodes(definition: Any) -> list[dict[str, Any]]:
    nodes = definition.get("nodes") if isinstance(definition, dict) else None
    return [node for node in nodes or [] if isinstance(node, dict) and node.get("type") == "platform_action"
            and dict(node.get("config") or {}).get("action") == CHANNEL_POST]


async def definition_post_errors(db: AsyncSession, definition: Any, workspace_id: str | None) -> list[dict[str, str]]:
    errors = []
    for node in post_nodes(definition):
        target = dict(dict(node.get("config") or {}).get("params") or {}).get("target")
        if refusal := await post_target_refusal(db, target, workspace_id):
            errors.append({"code": refusal["code"], "node_id": str(node.get("id") or ""),
                           "message": f"Post step '{node.get('id')}': {refusal['message']}"})
    return errors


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
    if classification_rank(level) is None:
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
