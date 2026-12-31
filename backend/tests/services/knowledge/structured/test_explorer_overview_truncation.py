"""An overview whose sample caps leave something out says so, even when the node window has room."""

from __future__ import annotations

import pytest
from sqlalchemy import delete, select

from app.models.project.knowledge_structured import KnowledgeStructuredEdge, KnowledgeStructuredNode
from app.services.knowledge.structured.explorer import structured_explorer
from tests.services.knowledge.structured.test_structured_graph_surfacing import _full

# Each shape maps a size to (source, target) pairs of (node type, index), and isolates one cap.
_SHAPES = {
    "edges_per_group": lambda size: [(("A", 0), ("B", 0))] * size,
    "seeds_per_type": lambda size: [(("A", index), ("B", index)) for index in range(size)],
    "node_types": lambda size: [((f"T{index:02}", 0), (f"T{index:02}", 0)) for index in range(size)],
    # A ring over 21 types: at most five nodes per type and ten edges per seed group.
    "edges_per_spine": lambda size: [
        ((f"T{index % 21:02}", index), (f"T{(index + 1) % size % 21:02}", (index + 1) % size))
        for index in range(size)
    ],
}


def _id(node: tuple[str, int]) -> str:
    return f"{node[0]}-{node[1]:03}"


async def _replace_graph(db, project_id: str, pairs: list, edge_type: str) -> None:
    template = await db.scalar(select(KnowledgeStructuredEdge).where(
        KnowledgeStructuredEdge.project_id == project_id, KnowledgeStructuredEdge.revision_id.is_not(None)))
    shared = {"project_id": project_id, "revision_id": template.revision_id, "profile": template.profile,
              "layer": "operations"}
    citations = list(template.citations)
    for model in (KnowledgeStructuredEdge, KnowledgeStructuredNode):
        await db.execute(delete(model).where(model.project_id == project_id))
    for node in sorted({node for pair in pairs for node in pair}):
        db.add(KnowledgeStructuredNode(**shared, node_type=node[0], node_key=_id(node), node_id=_id(node),
                                       label=_id(node), properties={}))
    for index, (source, target) in enumerate(pairs):
        db.add(KnowledgeStructuredEdge(**shared, edge_type=edge_type, edge_key=f"overview-{index:04}",
                                       source_id=_id(source), target_id=_id(target), properties={},
                                       citations=citations))
    await db.commit()


@pytest.mark.parametrize(("shape", "cap", "edge_type", "shown_over_cap"), [
    ("edges_per_group", 20, "mentions", 20),
    ("seeds_per_type", 5, "mentions", 5),
    ("seeds_per_type", 5, "runs_in", 6),
    ("node_types", 40, "mentions", 40),
    # The seed groups still reach the edge the spine sample left out.
    ("edges_per_spine", 100, "runs_in", 101),
])
async def test_overview_reports_a_cut_sample_that_fits_the_node_window(db, shape, cap, edge_type, shown_over_cap):
    _, auth = await _full(db)
    for size, shown, truncated in ((cap, cap, False), (cap + 1, shown_over_cap, shown_over_cap < cap + 1)):
        await _replace_graph(db, auth.project_id, _SHAPES[shape](size), edge_type)
        graph = await structured_explorer(db, authorized=auth, query="", focus_node_id="", max_nodes=150)
        assert len(graph["nodes"]) < 150 and len(graph["edges"]) == shown
        assert graph["truncated"] is truncated
