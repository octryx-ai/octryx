"""The admin graph, its lists and node detail apply the source permissions of the preview and the MCP tools: a denied
row is neither shown nor counted, and never uses up a limit."""

from __future__ import annotations

import json

import pytest

from app.models import KnowledgeCommunity
from app.services.knowledge.access.linked_rows import LinkedRowReader
from app.services.knowledge_graph import add_claim, merge_nodes, upsert_edge
from app.services.knowledge_graph.visualization import get_entity_node_detail, list_entity_graph
from app.services.knowledge_retrieval.entity_lookup import entity_tool_handlers
from tests.services.knowledge_graph import test_legacy_graph_source_access as seed

pytestmark = pytest.mark.asyncio

mcp_entity_search = entity_tool_handlers(LinkedRowReader)["entity_search"]

GRAPH = "/admin/chat/api/panel/knowledge/entity-graph"
HIDDEN = "linkedsecret"
MODES = ["skeleton", "query", "focus"]
TOTALS = ("total_nodes", "total_edges", "total_evidenced_edges", "total_claims")


async def _prepared(db, kind="evidence_key"):
    user = await seed._admin(db)
    project = await seed._workspace(db, user)
    ref = (await seed._source(db, user, project))[kind]
    ticket, linked = await seed._rows(db, project, ref)
    return user, project, ref, ticket, linked


async def _graph(client, mode, focus, **params):
    entry = {"skeleton": {}, "query": {"query": seed.WORD}, "focus": {"focus_node_id": focus.id}}[mode]
    response = await client.get(GRAPH, params={**params, **entry})
    assert response.status_code == 200
    return response.json()


async def _edge(db, project, source, target, *refs, text=""):
    await upsert_edge(
        db, project_id=project, edge_type="references", source_node_id=source.id, target_node_id=target.id,
        description=text, source_refs=list(refs), embed=False,
    )


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("scoped", [True, False])
@pytest.mark.parametrize("kind", seed.REF_KINDS)
async def test_denied_rows_leave_the_graph_and_every_count(admin_client, db, kind, scoped, mode):
    user, project, _, ticket, _ = await _prepared(db, kind)
    scope = {"project_id": project} if scoped else {"max_nodes": 400}
    before = await _graph(admin_client, mode, ticket, **scope)
    assert HIDDEN in json.dumps(before)

    await seed._restrict(db, project)

    after = await _graph(admin_client, mode, ticket, **scope)
    assert HIDDEN not in json.dumps(after)
    assert [before["stats"][key] - after["stats"][key] for key in TOTALS] == [1, 2, 2, 1]
    shown = {node["id"]: node for node in after["nodes"]}
    assert shown[ticket.id]["degree"] == 1
    assert after["stats"]["shown_edges"] == len(after["edges"])
    if mode == "query":
        assert before["stats"]["matched_nodes"] - after["stats"]["matched_nodes"] == 1
        if scoped:
            arguments = {"query": seed.WORD, "project_id": project, "limit": 25}
            found = await mcp_entity_search(db, user=user, arguments=arguments)
            assert {item["id"] for item in found["items"]} >= set(after["match_ids"])
            assert HIDDEN not in str(found)


@pytest.mark.parametrize("kind", seed.REF_KINDS)
async def test_a_denied_node_has_no_detail_and_no_focus(admin_client, db, kind):
    _, project, _, ticket, linked = await _prepared(db, kind)
    before = (await admin_client.get(f"{GRAPH}/node/{ticket.id}")).json()
    assert (before["total_claims"], before["total_relations"]) == (2, 3)
    await seed._restrict(db, project)

    denied = await admin_client.get(f"{GRAPH}/node/{linked.id}")
    missing = await admin_client.get(f"{GRAPH}/node/unknown")
    assert denied.status_code == missing.status_code == 404
    assert denied.json()["detail"] == missing.json()["detail"]
    focus = await _graph(admin_client, "focus", linked, project_id=project)
    assert focus["nodes"] == [] and focus["edges"] == []

    detail = (await admin_client.get(f"{GRAPH}/node/{ticket.id}")).json()
    assert HIDDEN not in json.dumps(detail)
    assert (detail["total_claims"], detail["total_relations"]) == (1, 1)
    assert len(detail["claims"]) == len(detail["relations"]) == 1


async def test_an_admitted_admin_keeps_the_restricted_rows(admin_client, db):
    user, project, _, ticket, linked = await _prepared(db)
    user.email = "graph-admin@example.com"
    await db.commit()
    before = [await _graph(admin_client, mode, ticket, project_id=project) for mode in MODES]
    await seed._restrict(db, project, user.email)
    assert [await _graph(admin_client, mode, ticket, project_id=project) for mode in MODES] == before
    assert (await admin_client.get(f"{GRAPH}/node/{linked.id}")).status_code == 200


@pytest.mark.parametrize("scoped", [True, False])
async def test_global_and_mixed_rows_never_reveal_a_denied_source(admin_client, db, scoped):
    _, project, key, ticket, _ = await _prepared(db)
    hidden = await seed._node(db, None, f"{seed.WORD} {HIDDEN} global", key)
    mixed = await seed._node(db, project, f"{seed.WORD} {HIDDEN} mixed", "ticket:OPS-2", key)
    shared = await seed._node(db, None, f"{seed.WORD} openglobal", "ticket:OPS-3")
    await _edge(db, None, shared, hidden, "ticket:OPS-3", text=f"to {HIDDEN}")
    await _edge(db, project, ticket, shared, "ticket:OPS-1", text="openlink")
    await add_claim(db, project_id=None, subject_node_id=shared.id, statement=f"{HIDDEN} global", source_refs=[key])
    await db.commit()
    await seed._restrict(db, project)

    scope = {"project_id": project} if scoped else {"max_nodes": 400}
    for mode in MODES:
        text = json.dumps(await _graph(admin_client, mode, shared, **scope))
        assert HIDDEN not in text and "openglobal" in text
    detail = await admin_client.get(f"{GRAPH}/node/{shared.id}")
    assert HIDDEN not in detail.text and "openlink" in detail.text
    assert (detail.json()["total_claims"], detail.json()["total_relations"]) == (0, 1)
    for node in (hidden, mixed):
        assert (await admin_client.get(f"{GRAPH}/node/{node.id}")).status_code == 404


@pytest.mark.parametrize("mode", MODES)
async def test_denied_rows_never_use_up_the_node_budget(admin_client, db, mode):
    _, project, key, ticket, _ = await _prepared(db)
    denied = [await seed._node(db, project, f"{seed.WORD} a{HIDDEN}{index}", key) for index in range(14)]
    for index, node in enumerate(denied):
        await _edge(db, project, ticket, node, "ticket:OPS-1")
        await _edge(db, project, node, denied[index - 1], "ticket:OPS-1")
    await db.commit()
    await seed._restrict(db, project)

    graph = await _graph(admin_client, mode, ticket, project_id=project, max_nodes=10)
    names = {node["display_name"] for node in graph["nodes"]}
    assert {seed.OPEN, f"{seed.WORD} opensession"} <= names and HIDDEN not in str(names)
    if mode == "focus":
        assert not graph["stats"]["truncated"]


async def test_lists_count_and_page_only_readable_rows(admin_client, db):
    user, project, _, ticket, _ = await _prepared(db)
    await seed._restrict(db, project)
    options = {"project_id": project, "visible": LinkedRowReader(db, user, [project])}
    stats = (await _graph(admin_client, "skeleton", ticket, project_id=project))["stats"]
    for kind, total in (
        ("entities", "total_nodes"), ("evidenced_relations", "total_evidenced_edges"),
        ("derived_relations", "total_derived_edges"), ("claims", "total_claims"),
    ):
        page = await list_entity_graph(db, kind=kind, page_size=200, **options)
        assert HIDDEN not in str(page) and page["total"] == stats[total]
    found = await list_entity_graph(db, kind="entities", query=seed.WORD, page_size=200, **options)
    assert HIDDEN not in str(found) and ticket.id in {item["id"] for item in found["items"]}


async def test_links_claim_objects_and_communities_follow_the_denied_node(admin_client, db):
    user, project, key, ticket, linked = await _prepared(db)
    twin = await seed._node(db, project, f"{HIDDEN} twin", "ticket:OPS-9")
    await merge_nodes(db, keep_node_id=ticket.id, merge_node_id=twin.id)
    twin.source_refs = [key]
    claim = await add_claim(
        db, project_id=project, subject_node_id=ticket.id, statement=f"Replaced by {HIDDEN}",
        source_refs=["ticket:OPS-1"],
    )
    claim.object_node_id = linked.id
    db.add(KnowledgeCommunity(
        project_id=project, project_scope=project, community_key="c1", title=HIDDEN,
        member_node_ids=[ticket.id, linked.id], size=2,
    ))
    await db.commit()
    before = (await _graph(admin_client, "skeleton", ticket, project_id=project))["stats"]
    await seed._restrict(db, project)

    after = (await _graph(admin_client, "skeleton", ticket, project_id=project))["stats"]
    assert before["total_communities"] - after["total_communities"] == 1
    assert before["total_claims"] - after["total_claims"] == 2
    visible = LinkedRowReader(db, user, None)
    detail = await get_entity_node_detail(db, node_id=ticket.id, visible=visible)
    assert detail["identity_links"] == [] and detail["total_claims"] == 1
