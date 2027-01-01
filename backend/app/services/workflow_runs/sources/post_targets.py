"""Whether a Post step may go to its place: bound to the run's Workspace, and classified for what that Workspace holds.
Publishing a definition and the step itself ask the same rule."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ....models import FlowPostTarget, Project
from ...data_policy_contract import DATA_POLICY_CONFIG_KEY
from ...model_gateway.data_policy.classification import classification_rank, resolve_data_classification
from ..platform.catalog import CHANNEL_POST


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


__all__ = ["definition_post_errors", "own_post_targets", "post_nodes", "post_target_refusal"]
