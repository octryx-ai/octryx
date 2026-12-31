"""Graph windows and citations follow current revisions even while indexed data survives."""

import pytest
from sqlalchemy import event, select

from app.models.project.knowledge_evidence import KnowledgeEvidenceSource, KnowledgeSourceHead, KnowledgeSourceRevision
from app.models.project.knowledge_source_acl import KnowledgeSourceAcl
from app.services.knowledge.ledger.citations import resolve_citations
from app.services.knowledge.structured.evidence_mentions import source_map
from app.services.knowledge.structured.graph_schema import graph_schema
from tests.services.knowledge.structured.test_structured_graph_surfacing import _full


async def test_map_pages_filter_before_loading_titles_and_citations(db):
    _, auth = await _full(db)
    queries = []

    def record(_conn, _cursor, statement, *_args):
        if statement.startswith(("SELECT", "WITH")):
            queries.append(statement)

    event.listen(db.bind.sync_engine, "before_cursor_execute", record)
    try:
        first = await source_map(db, auth, "Checkout", "", "", 1)
    finally:
        event.remove(db.bind.sync_engine, "before_cursor_execute", record)
    last = await source_map(db, auth, "Checkout", first["family"], "", 9999)
    assert first["total"] > first["size"]
    assert len(first["items"] + last["items"]) == first["total"]
    assert len({hit["revision_id"] for hit in first["items"] + last["items"]}) == first["total"]
    assert len(queries) <= 2
    assert queries[0].lower().count("lower(") == 1
    assert queries[0].lower().count("join knowledge_evidence_sources ") == 1
    assert "sum(" not in queries[0].lower()
    item = first["items"][0]
    filtered = await source_map(db, auth, "Checkout", first["family"], item["source_title"], 9999)
    assert filtered["groups"] == first["groups"]
    assert item["revision_id"] in {row["revision_id"] for row in filtered["items"]}


async def test_citation_cannot_resolve_outside_the_current_head(db):
    _, auth = await _full(db)
    page = await source_map(db, auth, "Checkout", "", "", 1)
    hit = page["items"][0]
    head = await db.get(KnowledgeSourceHead, hit["source_id"])
    head.current_revision_id = None
    await db.commit()
    assert not await resolve_citations(db, auth.project_id, (hit["evidence_key"],))


async def test_graph_empties_immediately_after_restriction(db):
    from app.services.knowledge.structured.explorer import structured_explorer

    _, auth = await _full(db)
    before = await structured_explorer(db, authorized=auth, query="", focus_node_id="", max_nodes=100)

    keys = await db.scalars(select(KnowledgeEvidenceSource.source_key).where(
        KnowledgeEvidenceSource.project_id == auth.project_id
    ))
    db.add_all(KnowledgeSourceAcl(project_id=auth.project_id, source_key=key, restriction="restricted")
               for key in keys)
    await db.commit()
    assert before["nodes"] and before["edges"]
    after = await structured_explorer(db, authorized=auth, query="", focus_node_id="", max_nodes=100)
    assert not after["nodes"] and not after["edges"]
    assert (await graph_schema(db, auth))["node_count"] == 0


async def test_hidden_alias_cannot_match_a_public_node(db):
    from app.models.project.knowledge_structured import KnowledgeStructuredEdge, KnowledgeStructuredNode
    from app.services.knowledge.structured.explorer import structured_explorer

    _, auth = await _full(db)
    edge = await db.scalar(select(KnowledgeStructuredEdge).where(KnowledgeStructuredEdge.revision_id.is_not(None)))
    node = await db.scalar(select(KnowledgeStructuredNode).where(KnowledgeStructuredNode.node_id == edge.source_id))

    revision = await db.scalar(select(KnowledgeSourceRevision).where(
        KnowledgeSourceRevision.project_id == auth.project_id,
        KnowledgeSourceRevision.id.not_in([node.revision_id, *(cite[0] for cite in edge.citations)]),
    ))
    db.add(KnowledgeStructuredNode(
        project_id=auth.project_id, revision_id=revision.id, profile=node.profile, layer=node.layer,
        node_type=node.node_type, node_key="additional-key", node_id=node.node_id, label="privatealias",
        properties={"stub": True},
    ))
    source = await db.get(KnowledgeEvidenceSource, revision.source_id)
    db.add(KnowledgeSourceAcl(project_id=auth.project_id, source_key=source.source_key, restriction="restricted"))
    await db.commit()
    result = await structured_explorer(db, authorized=auth, query="privatealias", focus_node_id="", max_nodes=100)
    assert not result["nodes"] and not result["edges"]


@pytest.mark.parametrize("proof", ["partial", "missing", "invalid_ordinal", "zero_ordinal", "hidden"])
async def test_graph_excludes_incomplete_proof(db, proof):
    from app.models.project.knowledge_structured import KnowledgeStructuredEdge
    from app.services.knowledge.structured.explorer import structured_explorer

    _, auth = await _full(db)
    edge = await db.scalar(select(KnowledgeStructuredEdge).where(KnowledgeStructuredEdge.revision_id.is_not(None)))
    before = await structured_explorer(db, authorized=auth, query="", focus_node_id=edge.source_id, max_nodes=100)
    assert edge.id in {item["id"] for item in before["edges"]}
    edge.citations = {
        "partial": [*edge.citations, ["incomplete"]],
        "missing": [],
        "invalid_ordinal": [[edge.revision_id, "missing", None]],
        "zero_ordinal": [[edge.revision_id, 0, None]],
        "hidden": [*edge.citations, ["unreadable-revision", 1, None]],
    }[proof]
    await db.commit()
    graph = await structured_explorer(db, authorized=auth, query="", focus_node_id=edge.source_id, max_nodes=100)
    assert edge.id not in {item["id"] for item in graph["edges"]}
