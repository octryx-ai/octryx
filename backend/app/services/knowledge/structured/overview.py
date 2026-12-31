"""The structured explorer's overview sample."""

from __future__ import annotations

from sqlalchemy import func, select, union_all
from sqlalchemy.ext.asyncio import AsyncSession

from ....models.project.knowledge_structured import KnowledgeStructuredEdge, KnowledgeStructuredNode

PER_TYPE = 5
MAX_TYPES = 40


async def domain_seeds(
    db: AsyncSession, project_id: str, profile_id: str, layers: tuple[str, ...], per_type: int = PER_TYPE
) -> tuple[dict[str, list[str]], bool]:
    # The best-connected node ids of each type, and whether a cap left a node or a type out.
    edge, node = KnowledgeStructuredEdge, KnowledgeStructuredNode
    scope = (edge.project_id == project_id, edge.profile == profile_id, edge.layer.in_(layers))
    ends = union_all(
        select(edge.source_id.label("nid")).where(*scope), select(edge.target_id.label("nid")).where(*scope)
    ).subquery()
    degree = select(ends.c.nid, func.count().label("degree")).group_by(ends.c.nid).subquery()
    typed = (
        select(node.node_id, node.node_type).where(node.project_id == project_id, node.profile == profile_id)
        .distinct().subquery()
    )
    ranked = select(
        typed.c.node_id, typed.c.node_type, degree.c.degree,
        func.row_number().over(partition_by=typed.c.node_type,
                               order_by=(degree.c.degree.desc(), typed.c.node_id)).label("rank"),
    ).join(degree, degree.c.nid == typed.c.node_id).subquery()
    rows = (await db.execute(
        select(ranked.c.node_type, ranked.c.node_id, ranked.c.rank).where(ranked.c.rank <= per_type + 1)
        .order_by(ranked.c.node_type, ranked.c.rank)
    )).all()
    seeds: dict[str, list[str]] = {}
    overflow = False
    for node_type, node_id, rank in rows:
        if rank <= per_type and (node_type in seeds or len(seeds) < MAX_TYPES):
            seeds.setdefault(str(node_type), []).append(str(node_id))
        else:
            overflow = True
    return seeds, overflow


__all__ = ["PER_TYPE", "domain_seeds"]
