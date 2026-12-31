"""The one set of graph rows a view may read: list, graph, totals and node detail all filter with these conditions."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any

from sqlalchemy import String, and_, cast, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ....models import Project
from ....models.project.knowledge_graph import KnowledgeClaim, KnowledgeGraphEdge, KnowledgeGraphNode

ACTIVE = "active"
BASIS_EVIDENCED = "evidenced"
BASIS_DERIVED = "derived"


@dataclass(frozen=True)
class GraphScope:

    project_id: str = ""
    exclude_project_ids: frozenset[str] = frozenset()
    node_types: tuple[str, ...] = ()

    @classmethod
    def of(cls, project_id: str, exclude_project_ids: frozenset[str], node_types: list[str] | None) -> GraphScope:
        types = {str(item or "").strip().lower() for item in node_types or []} - {""}
        return cls(project_id or "", frozenset(exclude_project_ids), tuple(sorted(types)))

    def untyped(self) -> GraphScope:
        return replace(self, node_types=())


def in_projects(column: Any, scope: GraphScope) -> Any:
    conditions = []
    if scope.project_id:
        conditions.append(column == scope.project_id)
    if scope.exclude_project_ids:
        conditions.append(column.not_in(sorted(scope.exclude_project_ids)))
    return or_(column.is_(None), and_(*conditions)) if conditions else True


def _where(*conditions: Any) -> list[Any]:
    return [condition for condition in conditions if condition is not True]


def node_conditions(scope: GraphScope) -> list[Any]:
    return _where(
        KnowledgeGraphNode.status == ACTIVE,
        in_projects(KnowledgeGraphNode.project_id, scope),
        KnowledgeGraphNode.node_type.in_(scope.node_types) if scope.node_types else True,
    )


def edge_conditions(scope: GraphScope) -> list[Any]:
    visible = select(KnowledgeGraphNode.id).where(*node_conditions(scope))
    return _where(
        KnowledgeGraphEdge.status == ACTIVE,
        in_projects(KnowledgeGraphEdge.project_id, scope),
        KnowledgeGraphEdge.source_node_id.in_(visible),
        KnowledgeGraphEdge.target_node_id.in_(visible),
    )


def claim_conditions(scope: GraphScope) -> list[Any]:
    visible = select(KnowledgeGraphNode.id).where(*node_conditions(scope))
    # A type filter selects claims by their subject; the object only has to be readable.
    objects = select(KnowledgeGraphNode.id).where(*node_conditions(scope.untyped()))
    return _where(
        KnowledgeClaim.status == ACTIVE,
        in_projects(KnowledgeClaim.project_id, scope),
        KnowledgeClaim.subject_node_id.in_(visible),
        or_(KnowledgeClaim.object_node_id.is_(None), KnowledgeClaim.object_node_id.in_(objects)),
    )


def has_evidence(column: Any) -> Any:
    return func.coalesce(cast(column, String), "null").not_in(["[]", "null", ""])


def basis_of(source_refs: Any) -> str:
    return BASIS_EVIDENCED if source_refs else BASIS_DERIVED


async def private_project_ids(db: AsyncSession, *, except_id: str | None = None) -> frozenset[str]:
    rows = await db.execute(select(Project.id).where(Project.access_mode == "private"))
    return frozenset(rows.scalars().all()) - {except_id}


async def searchable_project_ids(db: AsyncSession, scope: GraphScope) -> list[str] | None:
    if scope.project_id:
        return [scope.project_id]
    if not scope.exclude_project_ids:
        return None
    rows = await db.execute(select(Project.id).where(Project.id.not_in(sorted(scope.exclude_project_ids))))
    return list(rows.scalars().all()) or ["-"]  # never an empty list: that would mean "every Workspace"
