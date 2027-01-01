"""The entity graph and its lists read one visible set: filters apply before budgets, totals and pages add up."""

from __future__ import annotations

import pytest

from app.models import Project
from app.services.knowledge_graph import add_claim, merge_nodes, upsert_edge, upsert_node
from app.services.knowledge_graph.visualization import build_entity_graph, get_entity_node_detail, list_entity_graph
from tests.knowledge_evidence_seed_support import seed_workspace

pytestmark = pytest.mark.asyncio


async def _node(db, project_id, name, node_type="module"):
    return await upsert_node(
        db, project_id=project_id, node_type=node_type, node_key=f"{node_type}-{name}", display_name=name,
        embed=False, resolve_by_alias=False,
    )


async def _edge(db, project_id, source, target, *refs, edge_type="depends_on"):
    return await upsert_edge(
        db, project_id=project_id, edge_type=edge_type, source_node_id=source.id, target_node_id=target.id,
        source_refs=list(refs), embed=False,
    )


async def _all_items(db, **options):
    items, page = [], 1
    while True:
        result = await list_entity_graph(db, page=page, page_size=2, **options)
        items += result["items"]
        if not result["has_more"]:
            assert len(items) == result["total"]
            return items
        page += 1


async def _hub(db, *, hidden_project: str, project_id: str):
    hub = await _node(db, project_id, "central-hub", "repository")
    for index in range(30):
        await _edge(db, project_id, hub, await _node(db, hidden_project, f"hidden-{index}"), "src:hidden")
    visible = [await _node(db, project_id, f"visible-{index}", "service") for index in range(3)]
    for node in visible:
        await _edge(db, project_id, hub, node, "src:visible")
    return hub, {node.id for node in visible}


@pytest.mark.parametrize("mode", ["focus", "query"])
async def test_foreign_neighbours_never_use_up_the_node_budget(db, mode):
    project_id, other_id = await seed_workspace(db), await seed_workspace(db)
    hub, visible = await _hub(db, hidden_project=other_id, project_id=project_id)
    entry = {"focus_node_id": hub.id} if mode == "focus" else {"query": "central-hub"}
    graph = await build_entity_graph(db, project_id=project_id, max_nodes=10, **entry)
    assert {hub.id} | visible <= {node["id"] for node in graph["nodes"]}
    assert not any(node["display_name"].startswith("hidden-") for node in graph["nodes"])
    # The degree counts what the viewer can open, not relations into another Workspace.
    assert next(node for node in graph["nodes"] if node["id"] == hub.id)["degree"] == 3


async def test_excluded_workspaces_are_filtered_before_the_budget_and_from_totals(db):
    project_id, private_id = await seed_workspace(db), await seed_workspace(db)
    hub, visible = await _hub(db, hidden_project=private_id, project_id=project_id)
    excluded = frozenset({private_id})
    graph = await build_entity_graph(db, focus_node_id=hub.id, max_nodes=10, exclude_project_ids=excluded)
    assert {hub.id} | visible <= {node["id"] for node in graph["nodes"]}
    everything = await build_entity_graph(db, max_nodes=10)
    assert everything["stats"]["total_nodes"] - graph["stats"]["total_nodes"] == 30
    assert everything["stats"]["total_edges"] - graph["stats"]["total_edges"] == 30


async def test_the_type_filter_applies_to_neighbours_before_the_budget(db):
    project_id = await seed_workspace(db)
    hub, visible = await _hub(db, hidden_project=project_id, project_id=project_id)
    graph = await build_entity_graph(
        db, project_id=project_id, query="central-hub", node_types=["repository", "service"], max_nodes=10)
    ids = {node["id"] for node in graph["nodes"]}
    assert {hub.id} | visible <= ids
    assert {node["node_type"] for node in graph["nodes"]} <= {"repository", "service"}


async def test_a_focus_outside_the_workspace_shows_nothing(db):
    project_id, other_id = await seed_workspace(db), await seed_workspace(db)
    foreign, own = await _node(db, other_id, "foreign"), await _node(db, project_id, "own")
    await _edge(db, project_id, own, foreign, "src:1")
    graph = await build_entity_graph(db, project_id=project_id, focus_node_id=foreign.id)
    assert graph["nodes"] == [] and graph["edges"] == []


async def test_the_budget_reports_that_it_cut_the_graph(db):
    project_id = await seed_workspace(db)
    hub, _ = await _hub(db, hidden_project=project_id, project_id=project_id)
    cut = await build_entity_graph(db, project_id=project_id, focus_node_id=hub.id, max_nodes=10)
    whole = await build_entity_graph(db, project_id=project_id, focus_node_id=hub.id, max_nodes=100)
    assert cut["stats"]["truncated"] and cut["stats"]["shown_nodes"] == 10
    assert not whole["stats"]["truncated"] and whole["stats"]["shown_nodes"] == 34


async def test_lists_and_graph_totals_describe_the_same_rows(db):
    project_id, other_id = await seed_workspace(db), await seed_workspace(db)
    nodes = [await _node(db, project_id, f"node-{index}") for index in range(5)]
    evidenced = [await _edge(db, project_id, nodes[0], node, "src:1") for node in nodes[1:4]]
    derived = await _edge(db, project_id, nodes[1], nodes[2])
    retired = await _edge(db, project_id, nodes[2], nodes[3], "src:1")
    retired.status = "archived"
    crossing = await _edge(db, project_id, nodes[0], await _node(db, other_id, "foreign"), "src:1")
    await add_claim(db, project_id=project_id, subject_node_id=nodes[0].id, statement="Is central")
    await merge_nodes(db, keep_node_id=nodes[3].id, merge_node_id=nodes[4].id)

    scope = {"project_id": project_id}
    stats = (await build_entity_graph(db, **scope))["stats"]
    lists = {kind: await _all_items(db, kind=kind, **scope)
             for kind in ("entities", "evidenced_relations", "derived_relations", "claims")}
    ids = {kind: [item["id"] for item in items] for kind, items in lists.items()}
    assert all(len(found) == len(set(found)) for found in ids.values())
    assert {node.id for node in nodes[:4]} <= set(ids["entities"]) and nodes[4].id not in ids["entities"]
    assert {edge.id for edge in evidenced} <= set(ids["evidenced_relations"])
    assert derived.id in ids["derived_relations"] and derived.id not in ids["evidenced_relations"]
    assert not {retired.id, crossing.id} & {*ids["evidenced_relations"], *ids["derived_relations"]}
    assert stats["total_nodes"] == len(ids["entities"]) and stats["total_claims"] == len(ids["claims"])
    assert stats["total_evidenced_edges"] == len(ids["evidenced_relations"])
    assert stats["total_derived_edges"] == len(ids["derived_relations"])
    assert all(item["basis"] == "evidenced" and item["source_refs"] for item in lists["evidenced_relations"])
    assert all(item["basis"] == "derived" and not item["source_refs"] for item in lists["derived_relations"])


async def test_a_list_query_returns_the_matches_of_the_graph(db):
    project_id = await seed_workspace(db)
    for index in range(3):
        await _node(db, project_id, f"pagerank-widget {index}")
    graph = await build_entity_graph(db, project_id=project_id, query="pagerank-widget")
    items = await _all_items(db, kind="entities", project_id=project_id, query="pagerank-widget")
    assert [item["id"] for item in items] == graph["match_ids"] and len(items) >= 3


async def test_unknown_lists_and_unsupported_queries_are_refused(db):
    with pytest.raises(ValueError, match="Unknown entity graph list"):
        await list_entity_graph(db, kind="everything")
    with pytest.raises(ValueError, match="Only the entities list"):
        await list_entity_graph(db, kind="claims", query="x")


async def test_node_detail_never_names_a_private_peer_and_shows_link_origins(db):
    open_id, private_id = await seed_workspace(db), await seed_workspace(db)
    (await db.get(Project, private_id)).access_mode = "private"
    await db.flush()
    shared = await _node(db, None, f"shared-{open_id}", "product")
    twin = await _node(db, None, f"twin-{open_id}", "product")
    peer, secret = await _node(db, open_id, "peer"), await _node(db, private_id, "secret-peer")
    await _edge(db, open_id, peer, shared, "src:open")
    await _edge(db, private_id, secret, shared, "src:secret")
    await add_claim(db, project_id=private_id, subject_node_id=shared.id, statement="secret claim")
    await merge_nodes(db, keep_node_id=shared.id, merge_node_id=twin.id, evidence={"signal": "test"})

    detail = await get_entity_node_detail(db, node_id=shared.id)
    assert [relation["peer_name"] for relation in detail["relations"]] == ["peer"]
    assert detail["total_relations"] == 1 and detail["claims"] == [] and detail["total_claims"] == 0
    [link] = detail["identity_links"]
    assert (link["node_id"], link["origin"], link["evidence"]) == (twin.id, "reviewed", {"signal": "test"})
    # The private Workspace's own node still shows its own relations.
    own = await get_entity_node_detail(db, node_id=secret.id)
    assert [relation["peer_id"] for relation in own["relations"]] == [shared.id]
