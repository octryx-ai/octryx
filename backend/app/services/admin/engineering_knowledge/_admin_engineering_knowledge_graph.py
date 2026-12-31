"""What the graph review needs beside its edits: the nodes a viewer may see, their counts and the audit rows."""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ....models import AuditLog, EngineeringKnowledgeGraphNode
from ...engineering_knowledge.lifecycle_state import nodes_by_workspace
from ...engineering_knowledge.workspace_scope import WORKSPACE_SCOPE_TYPES
from ...workspace_access.private_workspace import hidden_private_ids


def _graph_audit(admin_id: str, action: str, resource_id: str, details: dict[str, Any], *,
                 project_id: str | None) -> AuditLog:
    return AuditLog(
        user_id=admin_id,
        action=action,
        resource_type="engineering_knowledge_graph",
        resource_id=resource_id,
        project_id=project_id,
        details=details,
    )


async def _node_workspace(db: AsyncSession, node_id: str) -> str | None:
    node = await db.get(EngineeringKnowledgeGraphNode, node_id)
    return next(iter(await nodes_by_workspace(db, [node]))) if node is not None else None


async def _visible_nodes(db: AsyncSession, viewer_id: str) -> list[Any]:
    node, hidden = EngineeringKnowledgeGraphNode, await hidden_private_ids(db, viewer_id)
    return [node.workspace_id.is_(None) | node.workspace_id.not_in(hidden),
            ~(node.scope_type.in_(WORKSPACE_SCOPE_TYPES) & func.coalesce(node.scope_id, "").in_(hidden))]


async def _graph_review_stats(db: AsyncSession, visible: list[Any]) -> dict[str, Any]:
    status_rows = (
        await db.execute(
            select(EngineeringKnowledgeGraphNode.status, func.count())
            .where(*visible)
            .group_by(EngineeringKnowledgeGraphNode.status)
            .order_by(EngineeringKnowledgeGraphNode.status.asc())
        )
    ).all()
    trust_rows = (
        await db.execute(
            select(EngineeringKnowledgeGraphNode.trust_level, func.count())
            .where(*visible)
            .group_by(EngineeringKnowledgeGraphNode.trust_level)
            .order_by(EngineeringKnowledgeGraphNode.trust_level.asc())
        )
    ).all()
    return {
        "status_counts": {str(status): int(count or 0) for status, count in status_rows},
        "trust_counts": {str(trust): int(count or 0) for trust, count in trust_rows},
    }
