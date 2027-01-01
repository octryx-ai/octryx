"""File impact of the native graph query: the node budget and the priority of other files."""

from __future__ import annotations

import pytest

from app.services.code_intelligence.graph_analytics import get_code_graph_affected
from tests.services.code_intelligence.workspace_graph_support import add_graph, add_repository, add_workspace

pytestmark = pytest.mark.asyncio


def _schema(tables: int) -> dict[str, dict]:
    nodes = {f"t{i}": {"node_type": "table", "path": "schema.sql"} for i in range(tables)}
    return {"file": {"node_type": "file", "path": "schema.sql"}, **nodes}


async def _impact(db, nodes, edges, **options):
    workspace = await add_workspace(db)
    repo = await add_repository(db, workspace, "repo")
    _, _, ids = await add_graph(db, repo, nodes, edges)
    options = {"path": "schema.sql", **options}
    return await get_code_graph_affected(db=db, repository_id=repo.id, project_id=workspace, **options), ids


def _files(result) -> list[str]:
    return [row["path"] for row in result["affected_files"]]


async def test_many_declarations_leave_room_for_dependents(db):
    nodes = {**_schema(60), "install": {"node_type": "file", "path": "install.sql"},
             "idx": {"node_type": "index", "path": "index.sql"}}
    result, ids = await _impact(db, nodes, [("install", "file", "references"), ("idx", "t59", "indexes")])
    assert _files(result) == ["index.sql", "install.sql"]
    assert ids["t59"] in result["seed_ids"]
    assert (result["status"], result["limits_reached"]) == ("truncated", ["seed_limit"])
    assert len(result["seed_ids"]) + len(result["affected_nodes"]) <= 50


async def test_other_files_win_the_free_slots_over_the_start_file(db):
    nodes = {**_schema(40), **{f"i{i}": {"node_type": "index", "path": "schema.sql"} for i in range(40)},
             "reader": {"node_type": "view", "path": "query.sql"}}
    edges = [(f"i{i}", f"t{i}", "indexes") for i in range(40)]
    result, _ = await _impact(db, nodes, [*edges, ("reader", "t39", "references")])
    assert _files(result) == ["query.sql"]
    assert "schema.sql" in {node["path"] for node in result["affected_nodes"]}, "internal evidence stays visible"
    assert "node_limit" in result["limits_reached"]


async def test_the_smallest_budget_keeps_the_other_file(db):
    nodes = {
        "file": {"node_type": "file", "path": "a.sql"},
        "table": {"node_type": "table", "path": "a.sql"},
        "local": {"node_type": "index", "path": "a.sql"},
        "outside": {"node_type": "index", "path": "z.sql"},
    }
    edges = [("local", "table", "indexes"), ("outside", "table", "indexes")]
    full, _ = await _impact(db, nodes, edges, path="a.sql")
    assert {path["path"] for path in full["paths"]} == {"a.sql", "z.sql"}
    assert _files(full) == ["z.sql"]
    limited, _ = await _impact(db, nodes, edges, path="a.sql", max_nodes=3)
    assert [path["path"] for path in limited["paths"]] == ["z.sql"]
    assert limited["truncated"]


async def test_the_edge_page_is_cut_after_other_files(db):
    nodes = {**_schema(1), **{f"i{i}": {"node_type": "index", "path": "schema.sql"} for i in range(505)},
             "reader": {"node_type": "view", "path": "query.sql"}}
    edges = [(f"i{i}", "t0", "indexes") for i in range(505)]
    result, _ = await _impact(db, nodes, [*edges, ("reader", "t0", "references")])
    assert _files(result) == ["query.sql"]
    assert "edge_limit" in result["limits_reached"]
