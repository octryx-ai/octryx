from __future__ import annotations

import json

import pytest

from app.models import CodeGraphNode
from app.services.code_intelligence.workspace_graph import get_workspace_summary, load_workspace_graph
from app.services.code_intelligence.workspace_scope import MAX_REPOSITORIES
from app.services.code_intelligence.workspace_snapshots import SnapshotLimits
from tests.services.code_intelligence.workspace_graph_support import add_graph, add_repository, add_workspace

pytestmark = pytest.mark.asyncio


async def test_summary_counts_only_authorized_repositories_of_the_workspace(db):
    workspace, other = await add_workspace(db), await add_workspace(db)
    visible = await add_repository(db, workspace, "visible")
    unlisted = await add_repository(db, workspace, "unlisted-sentinel")
    foreign = await add_repository(db, other, "foreign-sentinel")
    denied = await add_repository(
        db, workspace, "denied-sentinel", config_json={"operation_policy": {"read": False}}
    )
    inactive = await add_repository(db, workspace, "inactive-sentinel", is_active=False)
    for repo in (visible, unlisted, foreign, denied, inactive):
        await add_graph(db, repo, {"a": {}, "b": {}}, [("a", "b", "calls")])

    requested = [visible.id, foreign.id, denied.id, inactive.id, "missing"]
    result = await get_workspace_summary(db, workspace_id=workspace, repository_ids=requested)

    assert [row["id"] for row in result["repositories"]] == [visible.id]
    assert result["totals"] == {"repositories_counted": 1, "nodes": 2, "edges": 1}
    assert result["node_types"] == {"function": 2}
    assert result["relations"] == {"calls": 1}
    assert result["coverage"]["unavailable_repository_ids"] == [foreign.id, denied.id, inactive.id, "missing"]
    assert result["status"] == "partial"
    assert unlisted.id not in json.dumps(result)
    assert "sentinel" not in json.dumps(result)


async def test_repository_states_are_explicit(db):
    workspace = await add_workspace(db)
    never = await add_repository(db, workspace, "never")
    building = await add_repository(db, workspace, "building", last_index_status="running")
    failed = await add_repository(db, workspace, "failed", last_index_status="error")
    unpublished = await add_repository(db, workspace, "unpublished")
    await add_graph(db, unpublished, {"a": {}}, status="running")
    stale = await add_repository(db, workspace, "stale")
    graph_repo, _, _ = await add_graph(db, stale, {"a": {}}, revision=None)
    graph_repo.staleness_state = "stale"
    await db.flush()
    ids = [never.id, building.id, failed.id, unpublished.id, stale.id]

    result = await get_workspace_summary(db, workspace_id=workspace, repository_ids=ids)

    rows = {row["name"]: row for row in result["repositories"]}
    assert {name: row["state"] for name, row in rows.items()} == {
        "never": "not_indexed",
        "building": "indexing",
        "failed": "failed",
        "unpublished": "not_indexed",
        "stale": "stale",
    }
    assert rows["never"]["counts"] is rows["never"]["recorded"] is None
    assert rows["stale"]["warnings"] == ["stale_graph", "unknown_revision"]
    assert rows["stale"]["revision_kind"] == "index_run"
    assert rows["stale"]["revision"] == f"run:{rows['stale']['run_id']}"
    assert result["totals"]["repositories_counted"] == 1


async def test_clean_and_empty_scopes(db):
    workspace = await add_workspace(db)
    repo = await add_repository(db, workspace, "only")
    empty = await get_workspace_summary(db, workspace_id=workspace, repository_ids=[])
    assert (empty["status"], empty["repositories"], empty["totals"]["nodes"]) == ("no_repositories", [], 0)
    bare = await get_workspace_summary(db, workspace_id=workspace, repository_ids=[repo.id])
    assert bare["status"] == "graph_not_indexed"
    await add_graph(db, repo, {"a": {}})
    ready = await get_workspace_summary(db, workspace_id=workspace, repository_ids=[repo.id, repo.id])
    assert (ready["status"], ready["warnings"]) == ("ready", [])


async def test_scope_input_is_validated_and_bounded(db):
    workspace = await add_workspace(db)
    for workspace_id, repository_ids in ((" ", []), (workspace, "id")):
        with pytest.raises(ValueError):
            await get_workspace_summary(db, workspace_id=workspace_id, repository_ids=repository_ids)
    ids = [f"missing-{index}" for index in range(MAX_REPOSITORIES + 1)]
    result = await get_workspace_summary(db, workspace_id=workspace, repository_ids=ids)
    assert result["coverage"]["skipped_repository_ids"] == ids[-1:]
    assert result["limits_reached"] == ["repository_limit"]


async def test_snapshot_leaves_out_unusable_rows_and_says_so(db):
    workspace = await add_workspace(db)
    repo = await add_repository(db, workspace, "repo")
    nodes = {
        "a": {"line_start": 5, "line_end": 2, "node_metadata": {"qualified_name": "m.a", "secret": "sentinel"}},
        "old": {"is_stale": True},
        "external": {"path": None},
        "escape": {"path": "../escape.py"},
    }
    _, _, ids = await add_graph(db, repo, nodes, [("old", "a", "calls"), ("escape", "a", "calls")])

    graph = await load_workspace_graph(db, workspace_id=workspace, repository_ids=[repo.id])

    loaded = graph.loaded[repo.id]
    assert loaded.node_ids == {ids["a"]}
    assert (loaded.omitted_nodes, loaded.omitted_edges, loaded.edge_count) == (3, 2, 0)
    data = loaded.snapshot.as_dict()
    assert data["warnings"] == ["nodes_omitted", "edges_omitted"]
    assert data["nodes"][0]["qualified_name"] == "m.a"
    assert data["nodes"][0]["line_end"] is None
    assert "sentinel" not in json.dumps(data)


async def test_large_graph_is_cut_at_its_limits(db):
    workspace = await add_workspace(db)
    repo = await add_repository(db, workspace, "repo")
    names = [f"n{index}" for index in range(6)]
    await add_graph(db, repo, {name: {} for name in names}, [(name, "n0", "calls") for name in names[1:]])
    scope = {"workspace_id": workspace, "repository_ids": [repo.id]}

    by_node = await load_workspace_graph(db, **scope, limits=SnapshotLimits(nodes=3))
    assert len(by_node.loaded[repo.id].node_ids) == 3
    assert by_node.limits_reached == ["node_limit"]
    by_edge = await load_workspace_graph(db, **scope, limits=SnapshotLimits(edges=2))
    assert by_edge.loaded[repo.id].edge_count == 2
    assert by_edge.limits_reached == ["edge_limit"]


async def test_rows_of_another_run_are_never_read(db):
    workspace = await add_workspace(db)
    repo, second = await add_repository(db, workspace, "repo"), await add_repository(db, workspace, "second")
    _, _, ids = await add_graph(db, repo, {"a": {}, "gone": {}})
    await add_graph(db, second, {"b": {}})
    (await db.get(CodeGraphNode, ids["gone"])).is_current = False
    await db.flush()
    graph = await load_workspace_graph(db, workspace_id=workspace, repository_ids=[repo.id])
    assert graph.loaded.keys() == {repo.id}
    assert graph.loaded[repo.id].node_ids == {ids["a"]}
