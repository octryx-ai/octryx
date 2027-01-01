from __future__ import annotations

import json

import pytest
from octryx_code_intelligence import Ref

from app.models import CodeGraphNode
from app.services.code_intelligence.workspace_impact import get_workspace_impact
from app.services.code_intelligence.workspace_snapshots import SnapshotLimits
from tests.services.code_intelligence.workspace_graph_support import add_graph, add_repository, add_workspace

pytestmark = pytest.mark.asyncio


async def _two_repositories(db):
    workspace = await add_workspace(db)
    provider = await add_repository(db, workspace, "provider")
    consumer = await add_repository(db, workspace, "consumer")
    _, _, service = await add_graph(
        db,
        provider,
        {"api": {}, "handler": {}, "check": {"node_type": "test", "path": "tests/test_api.py"}},
        [("handler", "api", "calls"), ("api", "check", "tested_by")],
    )
    _, _, client = await add_graph(
        db, consumer, {"client": {}, "page": {}}, [("page", "client", "calls")], revision="rev-2"
    )
    scope = {"workspace_id": workspace, "repository_ids": [provider.id, consumer.id], "repository_id": provider.id}
    return scope, provider, consumer, service, client


async def test_impact_is_bound_to_revisions_and_never_joins_implicitly(db):
    scope, provider, _, service, _ = await _two_repositories(db)
    result = await get_workspace_impact(db, **scope, query="api", expected_revision="rev-1")
    assert (result["status"], result["revision"], result["truncated"]) == ("ready", "rev-1", False)
    assert [path["relations"] for path in result["paths"]] == [["calls"]]
    assert result["paths"][0]["reference_lines"] == [2]
    assert result["affected_files"] == [
        {"repository": provider.id, "revision": "rev-1", "path": "src/handler.py"}
    ]
    assert [test["reason"] for test in result["test_candidates"]] == ["tested_by"]
    assert result["seed_ids"] == [Ref(provider.id, "rev-1", service["api"]).key()]
    assert result["contract_link_count"] == 0
    json.dumps(result)


def _evidence(side: str, line: int) -> dict:
    row = {"side": side, "method": "GET", "route": "/items", "line": line, "complete": True}
    return {"http_contracts": [row]}


async def _declare(db, provider, consumer, service, client) -> dict:
    (await db.get(CodeGraphNode, service["api"])).node_metadata = _evidence("provider", 4)
    (await db.get(CodeGraphNode, client["client"])).node_metadata = _evidence("consumer", 3)
    await db.flush()
    return {
        "method": "GET",
        "route": "/items",
        "consumer": consumer.id,
        "consumer_revision": "rev-2",
        "consumer_path": "src/client.py",
        "consumer_line": 3,
        "consumer_operation": "client",
        "provider": provider.id,
        "provider_revision": "rev-1",
        "provider_path": "src/api.py",
        "provider_line": 4,
        "provider_operation": "api",
    }


async def test_declared_contract_reaches_the_other_repository(db):
    scope, provider, consumer, service, client = await _two_repositories(db)
    declaration = await _declare(db, provider, consumer, service, client)
    assert (await get_workspace_impact(db, **scope, query="api"))["contract_link_count"] == 0

    result = await get_workspace_impact(db, **scope, query="api", declarations=[declaration])

    assert (result["status"], result["contract_link_count"], result["contract_warnings"]) == ("ready", 1, [])
    assert {(item["repository"], item["path"]) for item in result["affected_files"]} == {
        (provider.id, "src/handler.py"), (consumer.id, "src/client.py"), (consumer.id, "src/page.py"),
    }
    page = next(path for path in result["paths"] if path["path"] == "src/page.py")
    assert (page["relations"], page["revision"]) == (["consumes", "calls"], "rev-2")


async def test_unverified_or_unauthorized_contracts_are_warnings_not_links(db):
    scope, provider, consumer, service, client = await _two_repositories(db)
    declaration = await _declare(db, provider, consumer, service, client)
    old = {**declaration, "consumer_revision": "rev-1"}
    result = await get_workspace_impact(db, **scope, query="api", declarations=[old, "text"])
    assert (result["status"], result["contract_link_count"]) == ("partial", 0)
    assert [row["code"] for row in result["contract_warnings"]] == ["revision_mismatch", "invalid_declaration"]
    provider_only = {**scope, "repository_ids": [provider.id]}
    hidden = await get_workspace_impact(db, **provider_only, query="api", declarations=[declaration])
    assert [row["code"] for row in hidden["contract_warnings"]] == ["snapshot_missing"]
    assert {node["repository"] for node in hidden["nodes"]} == {provider.id}


async def test_contract_endpoints_of_a_large_repository_are_loaded(db):
    scope, provider, consumer, service, client = await _two_repositories(db)
    declaration = await _declare(db, provider, consumer, service, client)
    noisy = await add_repository(db, scope["workspace_id"], "noisy")
    nodes = {**{f"a{index}": {} for index in range(8)}, "client": {"node_metadata": _evidence("consumer", 3)}}
    await add_graph(db, noisy, nodes, revision="rev-2")
    result = await get_workspace_impact(
        db, **{**scope, "repository_ids": [provider.id, noisy.id]}, query="api",
        declarations=[{**declaration, "consumer": noisy.id}], limits=SnapshotLimits(nodes=4),
    )
    assert result["contract_link_count"] == 1
    assert (noisy.id, "src/client.py") in {(row["repository"], row["path"]) for row in result["affected_files"]}
    assert result["status"] == "truncated"


async def test_selection_is_exact_and_ambiguity_is_a_state(db):
    workspace = await add_workspace(db)
    repo = await add_repository(db, workspace, "repo")
    nodes = {"one": {"name": "run"}, "two": {"name": "run"}, "route": {"node_metadata": {"route_path": "/items"}}}
    _, _, ids = await add_graph(db, repo, nodes)
    scope = {"workspace_id": workspace, "repository_ids": [repo.id], "repository_id": repo.id}

    ambiguous = await get_workspace_impact(db, **scope, query="run")
    assert ambiguous["status"] == "needs_clarification"
    assert {row["id"] for row in ambiguous["candidates"]} == {ids["one"], ids["two"]}
    assert (await get_workspace_impact(db, **scope, query="run", path="src/one.py"))["status"] == "ready"
    assert (await get_workspace_impact(db, **scope, query="/items"))["status"] == "ready"
    assert (await get_workspace_impact(db, **scope, query="ru"))["status"] == "node_not_found"
    mismatch = await get_workspace_impact(db, **scope, query="/items", expected_revision="old")
    assert (mismatch["status"], mismatch["paths"]) == ("revision_mismatch", [])
    with pytest.raises(ValueError):
        await get_workspace_impact(db, **scope)


async def test_a_repository_outside_the_authorized_ids_reads_as_missing(db):
    scope, _, consumer, _, client = await _two_repositories(db)
    foreign = await add_repository(db, await add_workspace(db), "foreign")
    _, _, ids = await add_graph(db, foreign, {"api": {}})
    provider_only = {**scope, "repository_ids": scope["repository_ids"][:1]}
    for repository_id in (consumer.id, foreign.id, "missing"):
        result = await get_workspace_impact(db, **{**provider_only, "repository_id": repository_id}, query="api")
        assert (result["status"], result["nodes"]) == ("repository_unavailable", [])
        assert "foreign" not in json.dumps(result) and "consumer" not in json.dumps(result)
    for node_id in (ids["api"], client["client"]):
        assert (await get_workspace_impact(db, **scope, node_id=node_id))["status"] == "node_not_found"


async def test_file_impact_starts_at_its_declarations_and_respects_the_budget(db):
    workspace = await add_workspace(db)
    repo = await add_repository(db, workspace, "repo")
    nodes = {
        "file": {"node_type": "file", "path": "src/lib.py"},
        "f": {"path": "src/lib.py"},
        "g": {"path": "src/lib.py"},
        "near": {},
        "far": {},
    }
    edges = [("near", "f", "calls"), ("near", "g", "calls"), ("far", "near", "calls")]
    _, _, ids = await add_graph(db, repo, nodes, edges)
    scope = {"workspace_id": workspace, "repository_ids": [repo.id], "repository_id": repo.id, "path": "src/lib.py"}

    result = await get_workspace_impact(db, **scope)
    assert len(result["seed_ids"]) == 3
    assert [(item["path"], item["distance"]) for item in result["paths"]] == [("src/near.py", 1), ("src/far.py", 2)]
    limited = await get_workspace_impact(db, **scope, max_nodes=4)
    assert [item["path"] for item in limited["paths"]] == ["src/near.py"]
    assert (limited["status"], limited["limits_reached"]) == ("truncated", ["node_limit"])
    kept = {node["id"] for node in limited["nodes"]}
    assert all({edge["source_node_id"], edge["target_node_id"]} <= kept for edge in limited["edges"])
    one = await get_workspace_impact(db, **scope, max_nodes=1)
    assert one["seed_ids"] == [Ref(repo.id, "rev-1", ids["file"]).key()]
    assert "seed_limit" in one["limits_reached"]


async def test_a_graph_over_its_limit_is_read_around_the_selected_node(db):
    workspace = await add_workspace(db)
    repo = await add_repository(db, workspace, "repo")
    # The noise sorts before the selected nodes, so a plain first page would hold none of them.
    noise = {f"a{index}": {} for index in range(8)}
    nodes = {**noise, "z_target": {}, "z_caller": {}, "z_check": {"node_type": "test"}}
    edges = [("z_caller", "z_target", "calls"), ("z_target", "z_check", "tested_by")]
    await add_graph(db, repo, nodes, edges)
    result = await get_workspace_impact(
        db, workspace_id=workspace, repository_ids=[repo.id], repository_id=repo.id, query="z_target",
        limits=SnapshotLimits(nodes=4),
    )
    assert [item["path"] for item in result["paths"]] == ["src/z_caller.py"]
    assert [item["path"] for item in result["test_candidates"]] == ["src/z_check.py"]
    assert (result["status"], result["limits_reached"]) == ("truncated", ["node_limit"])
    assert result["repositories"][0]["loaded"]["nodes"] == 4


async def test_sql_file_impact_follows_table_and_view_declarations(db):
    workspace = await add_workspace(db)
    repo = await add_repository(db, workspace, "repo")
    nodes = {kind: {"node_type": kind, "path": "schema.sql"} for kind in ("file", "table", "view", "column")}
    nodes.update({"idx": {"path": "index.sql"}, "reader": {"path": "query.sql"}})
    await add_graph(db, repo, nodes, [("idx", "table", "indexes"), ("reader", "view", "references")])
    scope = {"workspace_id": workspace, "repository_ids": [repo.id], "repository_id": repo.id, "path": "schema.sql"}
    result = await get_workspace_impact(db, **scope)
    assert len(result["seed_ids"]) == 3
    assert {item["path"] for item in result["paths"]} == {"index.sql", "query.sql"}
    limited = await get_workspace_impact(db, **scope, max_nodes=2)
    assert limited["truncated"] and "seed_limit" in limited["limits_reached"]


@pytest.mark.parametrize(("target", "budget"), [("t0", 25), ("t29", 100)])
async def test_many_declarations_leave_room_for_dependents(db, target, budget):
    workspace = await add_workspace(db)
    repo = await add_repository(db, workspace, "repo")
    nodes = {f"t{i}": {"node_type": "table", "path": "schema.sql", "line_start": i + 1, "line_end": i + 1}
             for i in range(30)}
    nodes.update({"file": {"node_type": "file", "path": "schema.sql"}, "idx": {"path": "index.sql"}})
    await add_graph(db, repo, nodes, [("idx", target, "indexes")])
    result = await get_workspace_impact(
        db, workspace_id=workspace, repository_ids=[repo.id], repository_id=repo.id, path="schema.sql", max_nodes=budget
    )
    assert [item["path"] for item in result["paths"]] == ["index.sql"]
    assert "seed_limit" in result["limits_reached"]


async def test_file_impact_prioritizes_other_files_without_dropping_internal_evidence(db):
    workspace = await add_workspace(db)
    repo = await add_repository(db, workspace, "repo")
    nodes = {
        "file": {"node_type": "file", "path": "a.sql"},
        "table": {"node_type": "table", "path": "a.sql"},
        "local": {"node_type": "index", "path": "a.sql"},
        "outside": {"node_type": "index", "path": "z.sql"},
    }
    await add_graph(db, repo, nodes, [("local", "table", "indexes"), ("outside", "table", "indexes")])
    scope = {"workspace_id": workspace, "repository_ids": [repo.id], "repository_id": repo.id, "path": "a.sql"}
    full = await get_workspace_impact(db, **scope)
    assert {p["path"] for p in full["paths"]} == {"a.sql", "z.sql"}
    assert [f["path"] for f in full["affected_files"]] == ["z.sql"]
    limited = await get_workspace_impact(db, **scope, max_nodes=3)
    assert limited["truncated"] and [p["path"] for p in limited["paths"]] == ["z.sql"]
