"""Every readable name match is reachable: counted, paged and shown even without a relationship."""

import pytest
from sqlalchemy import select

from app.models.project.knowledge_evidence import KnowledgeEvidenceSource, KnowledgeSourceRevision
from app.models.project.knowledge_source_acl import KnowledgeSourceAcl
from app.models.project.knowledge_structured import KnowledgeStructuredNode
from app.services.auth import create_access_token
from app.services.knowledge.structured.facts import node_id
from app.services.knowledge.structured.graph_schema import graph_schema
from app.services.knowledge.structured.workspace_graph import _merge_structured, build_workspace_graph
from tests.services.knowledge.structured.test_structured_graph_surfacing import _full

TERM = "zebraterm"


async def _isolated(db, auth, count, prefix="open", source_key="servicenow.sn.inc"):
    template = await db.scalar(select(KnowledgeStructuredNode).join(
        KnowledgeSourceRevision, KnowledgeSourceRevision.id == KnowledgeStructuredNode.revision_id
    ).join(KnowledgeEvidenceSource, KnowledgeEvidenceSource.id == KnowledgeSourceRevision.source_id).where(
        KnowledgeStructuredNode.project_id == auth.project_id, KnowledgeEvidenceSource.source_key == source_key,
    ))
    ids = set()
    for number in range(count):
        key = f"{prefix}-{number}"
        identifier = node_id("Service", key)
        ids.add(identifier)
        db.add(KnowledgeStructuredNode(
            project_id=auth.project_id, revision_id=template.revision_id, profile=template.profile,
            layer="operations", node_type="Service", node_key=key, node_id=identifier,
            label=f"{TERM} {key}", properties={},
        ))
    await db.commit()
    return ids


async def _restrict(db, auth, source_key):
    db.add(KnowledgeSourceAcl(project_id=auth.project_id, source_key=source_key, restriction="restricted"))
    await db.commit()


async def _graph(db, auth, **options):
    return await build_workspace_graph(db, runtime=None, authorized=auth, **{"query": TERM, **options})


async def test_a_match_without_a_relationship_is_found_and_can_be_focused(db):
    _, auth = await _full(db)
    (identifier,) = await _isolated(db, auth, 1)
    graph = await _graph(db, auth)
    assert graph["state"] == "ok" and not graph["truncated"]
    assert [(node["id"], node["degree"], node["matched"]) for node in graph["nodes"]] == [(identifier, 0, True)]
    assert graph["stats"]["structured_matches"]["total"] == 1
    focused = await _graph(db, auth, query="", focus_node_id=identifier)
    assert focused["state"] == "ok" and [node["id"] for node in focused["nodes"]] == [identifier]
    other_layer = await _graph(db, auth, query="", focus_node_id=identifier, layers=("manual",))
    assert not other_layer["nodes"]


async def test_more_matches_than_one_window_are_counted_and_every_page_is_disjoint(db):
    _, auth = await _full(db)
    expected = await _isolated(db, auth, 80)
    window = await _graph(db, auth)
    assert window["truncated"] and len(window["match_ids"]) == 50
    assert window["stats"]["structured_matches"] == {"total": 80, "page": 0, "page_size": 50, "has_next": True}
    assert (await graph_schema(db, auth, TERM))["match_count"] == 80
    pages = [await _graph(db, auth, match_page=page) for page in (1, 2)]
    ids = [node["id"] for page in pages for node in page["nodes"]]
    assert len(ids) == 80 and set(ids) == expected
    assert [page["stats"]["structured_matches"]["has_next"] for page in pages] == [True, False]
    late = await _graph(db, auth, match_page=999)
    assert late["stats"]["structured_matches"]["page"] == 2 and late["nodes"] == pages[1]["nodes"]


async def test_exactly_one_full_page_is_not_reported_as_cut(db):
    _, auth = await _full(db)
    await _isolated(db, auth, 50)
    graph = await _graph(db, auth)
    assert not graph["truncated"]
    assert graph["stats"]["structured_matches"] == {"total": 50, "page": 0, "page_size": 50, "has_next": False}


@pytest.mark.parametrize("max_nodes", [2, 3, 50])
async def test_small_windows_reach_every_match(db, max_nodes):
    _, auth = await _full(db)
    expected = await _isolated(db, auth, 4)
    seen, page = set(), 1
    while True:
        graph = await _graph(db, auth, max_nodes=max_nodes, match_page=page)
        assert len(graph["nodes"]) <= max_nodes
        seen.update(node["id"] for node in graph["nodes"])
        if not graph["stats"]["structured_matches"]["has_next"]:
            break
        page += 1
    assert seen == expected


async def test_restricted_matches_leave_no_trace_in_nodes_totals_or_pages(db):
    _, auth = await _full(db)
    visible = await _isolated(db, auth, 3)
    hidden = await _isolated(db, auth, 60, prefix="secret", source_key="servicenow.sn.chg")
    assert (await _graph(db, auth))["stats"]["structured_matches"]["total"] == 63
    await _restrict(db, auth, "servicenow.sn.chg")
    for page in (0, 1, 2):
        graph = await _graph(db, auth, match_page=page)
        assert {node["id"] for node in graph["nodes"]} == visible
        assert graph["stats"]["structured_matches"]["total"] == 3 and not graph["truncated"]
        assert "secret" not in str(graph)
    focused = await _graph(db, auth, query="", focus_node_id=next(iter(hidden)))
    assert not focused["nodes"] and focused["state"] == "no_matches"
    await _restrict(db, auth, "servicenow.sn.inc")
    gone = await _graph(db, auth)
    assert gone["state"] == "no_matches" and gone["stats"]["structured_matches"]["total"] == 0


async def test_match_pages_over_http(client, db):
    user, auth = await _full(db)
    await _isolated(db, auth, 51)
    path = f"/api/v1/workspaces/{auth.project_id}/knowledge/graph/explorer"
    headers = {"Authorization": f"Bearer {create_access_token(user.id)}"}
    assert (await client.get(path, params={"query": TERM, "match_page": 2})).status_code == 401
    second = await client.get(path, params={"query": TERM, "match_page": 2, "layers": "operations"}, headers=headers)
    assert second.status_code == 200 and len(second.json()["nodes"]) == 1
    for invalid in ({}, {"query": TERM, "source_page": 1}, {"query": TERM, "focus_node_id": "x"},
                    {"query": TERM, "expand_node_id": "x"}, {"query": TERM, "layers": "extracted"},
                    {"query": TERM, "layers": "evidence"}):
        response = await client.get(path, params={**invalid, "match_page": 1}, headers=headers)
        assert response.status_code == 422, invalid


def test_matches_pushed_out_by_extracted_nodes_are_reported_as_remaining():
    result = {"nodes": [{"id": "extracted"}], "edges": [], "truncated": False}
    matches = {"total": 2, "page": 0, "page_size": 50, "has_next": False}
    structured = {"nodes": [{"id": "a", "matched": True}, {"id": "b", "matched": True}], "edges": [],
                  "truncated": False, "matches": matches}
    _merge_structured(result, structured, 2)
    assert [node["id"] for node in result["nodes"]] == ["extracted", "a"]
    assert result["truncated"] and matches["has_next"]
