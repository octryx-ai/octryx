"""Bounded walks over the stored native code graph, and the declarations a file walk starts from."""

from __future__ import annotations

from collections.abc import Sequence

from octryx_code_intelligence import Walk
from octryx_code_intelligence.traversal import FILE_IMPACT_DECLARATIONS, file_seed_limit
from sqlalchemy import case, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.models import CodeGraphEdge, CodeGraphNode
from app.services.code_intelligence.graph_query_serializers import serialize_edge
from app.services.code_intelligence.graph_query_support import GraphContext, load_edges

_EDGE_PAGE = 500


async def walk_graph(
    db: AsyncSession,
    *,
    ctx: GraphContext,
    start_id: str,
    depth_cap: int,
    node_cap: int,
    direction: str,
    relation: str,
    declarations: Sequence[str] = (),
    other_files_first: bool = False,
) -> tuple[Walk, dict[str, CodeGraphEdge]]:
    room = file_seed_limit(node_cap) - 1
    walk = Walk([start_id, *declarations[:room]], depth=depth_cap, max_nodes=node_cap, direction=direction)
    if len(declarations) > room:
        walk.reasons.add("seed_limit")
    # The page is cut in SQL, so the priority of the walk has to hold there too.
    ranks = (case((_within_one_file(), 1), else_=0),) if other_files_first else ()
    rows = {}
    while walk.frontier:
        found = await load_edges(
            db, ctx=ctx, node_ids=walk.frontier, direction=direction, relation=relation, limit=_EDGE_PAGE + 1,
            ranks=ranks,
        )
        page = found[:_EDGE_PAGE]
        nodes = await _endpoint_paths(db, ctx, page) if other_files_first else None
        walk.advance((serialize_edge(edge) for edge in page), more=len(found) > _EDGE_PAGE, nodes=nodes)
        rows.update({edge.id: edge for edge in page if edge.id in walk.edges})
    return walk, rows


async def file_declarations(
    db: AsyncSession, *, ctx: GraphContext, path: str, direction: str, relation: str, limit: int
) -> list[str]:
    # Declarations of a file. Those linked to other files come first, as not all may fit.
    node = CodeGraphNode
    statement = select(node.id).where(
        node.run_id == ctx.run.id,
        node.is_current.is_(True),
        node.path == path,
        node.node_type.in_(sorted(FILE_IMPACT_DECLARATIONS)),
    )
    linked = linked_to_other_file(ctx.run.id, direction, relation)
    return list(await db.scalars(statement.order_by(case((linked, 0), else_=1), node.id).limit(limit)))


def _within_one_file():
    source, target = aliased(CodeGraphNode), aliased(CodeGraphNode)
    return (
        select(source.id)
        .join(target, source.path.is_not_distinct_from(target.path))
        .where(source.id == CodeGraphEdge.source_node_id, target.id == CodeGraphEdge.target_node_id)
        .correlate(CodeGraphEdge)
        .exists()
    )


def linked_to_other_file(run_id: str, direction: str, relation: str):
    edge, other = CodeGraphEdge, aliased(CodeGraphNode)
    ends = []
    if direction != "outgoing":
        ends.append((edge.target_node_id, edge.source_node_id))
    if direction != "incoming":
        ends.append((edge.source_node_id, edge.target_node_id))
    wanted = edge.relation == relation if relation else edge.relation.not_in(("defines", "contains"))
    return or_(
        *(
            select(edge.id)
            .join(other, other.id == far)
            .where(
                edge.run_id == run_id,
                edge.is_current.is_(True),
                wanted,
                own == CodeGraphNode.id,
                other.run_id == run_id,
                other.is_current.is_(True),
                other.is_stale.is_(False),
                other.path != CodeGraphNode.path,
            )
            .correlate(CodeGraphNode)
            .exists()
            for own, far in ends
        )
    )


async def _endpoint_paths(db: AsyncSession, ctx: GraphContext, edges: list[CodeGraphEdge]) -> dict[str, dict]:
    ids = {key for edge in edges for key in (edge.source_node_id, edge.target_node_id)}
    if not ids:
        return {}
    node = CodeGraphNode
    found = await db.execute(select(node.id, node.path).where(node.run_id == ctx.run.id, node.id.in_(ids)))
    paths = {key: path for key, path in found}
    # An endpoint may be missing from the run. The walk still orders its edge and reports the gap later.
    return {key: {"path": paths.get(key)} for key in ids}


__all__ = ["file_declarations", "walk_graph"]
