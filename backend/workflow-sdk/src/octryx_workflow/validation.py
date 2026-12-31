"""Structural checks shared by publication and resumption."""

from collections.abc import Collection, Sequence
from dataclasses import dataclass

from .graph import EDGE_LOOP, EDGE_NEXT, Edge, ancestors


@dataclass(frozen=True, slots=True)
class EdgeIssue:
    code: str
    edge: Edge


def validate_edges(node_ids: Collection[str], edges: Sequence[Edge]) -> list[EdgeIssue]:
    """Check endpoints, durable identities, edge types and bounded back edges."""
    issues = []
    seen: set[str] = set()
    for edge in edges:
        if edge.id in seen:
            issues.append(EdgeIssue("duplicate_edge_id", edge))
        seen.add(edge.id)
        if edge.source not in node_ids or edge.target not in node_ids:
            issues.append(EdgeIssue("unknown_edge_node", edge))
            continue
        if edge.kind not in (EDGE_NEXT, EDGE_LOOP):
            issues.append(EdgeIssue("edge_kind", edge))
        if edge.kind == EDGE_LOOP:
            if type(edge.max_iterations) is not int or edge.max_iterations < 1:
                issues.append(EdgeIssue("unbounded_loop", edge))
            if edge.target != edge.source and edge.target not in ancestors(edge.source, edges):
                issues.append(EdgeIssue("loop_not_back_edge", edge))
        elif edge.max_iterations is not None:
            issues.append(EdgeIssue("limit_on_next_edge", edge))
    return issues


def resumable_loop(node_ids: Collection[str], edges: Sequence[Edge], edge_id: str) -> Edge | None:
    """Old saved definitions may predate the unique-ID check. Never pick an arbitrary match."""
    matches = [edge for edge in edges if edge.id == edge_id]
    if len(matches) != 1 or matches[0].kind != EDGE_LOOP:
        return None
    if any(issue.edge.id == edge_id for issue in validate_edges(node_ids, edges)):
        return None
    return matches[0]
