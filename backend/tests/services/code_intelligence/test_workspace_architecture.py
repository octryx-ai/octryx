from __future__ import annotations

import json

import pytest
from sqlalchemy import update

from app.models import CodeGraphEdge
from app.services.code_intelligence.workspace_architecture import get_workspace_architecture
from app.services.code_intelligence.workspace_snapshots import SnapshotLimits
from tests.services.code_intelligence.contract_inputs_support import add_profile, declaration
from tests.services.code_intelligence.workspace_graph_support import add_graph, add_repository, add_workspace

pytestmark = pytest.mark.asyncio


async def test_every_published_repository_is_mapped_with_its_isolated_files(db):
    workspace = await add_workspace(db)
    first, second = await add_repository(db, workspace, "first"), await add_repository(db, workspace, "second")
    secret = {"node_metadata": {"secret": "sentinel"}, "signature": "sentinel"}
    await add_graph(db, first, {"a": secret, "b": {}, "alone": {}}, [("a", "b", "calls"), ("b", "alone", "contains")])
    await add_graph(db, second, {"a": {}}, revision="rev-2")

    result = await get_workspace_architecture(db, workspace_id=workspace, repository_ids=[second.id, first.id])

    assert set(result) == {"workspace_id", "status", "limits_reached", "repositories", "files", "links"}
    assert (result["workspace_id"], result["status"], result["limits_reached"]) == (workspace, "ready", [])
    assert result["repositories"] == [
        {"id": first.id, "name": "first", "revision": "rev-1", "state": "ready"},
        {"id": second.id, "name": "second", "revision": "rev-2", "state": "ready"},
    ]
    files = {(row["repository"], row["path"]): row for row in result["files"]}
    assert {key: row["revision"] for key, row in files.items()} == {
        (first.id, "src/a.py"): "rev-1", (first.id, "src/b.py"): "rev-1", (first.id, "src/alone.py"): "rev-1",
        (second.id, "src/a.py"): "rev-2",
    }
    assert result["links"] == [{
        "source": files[first.id, "src/a.py"]["id"], "target": files[first.id, "src/b.py"]["id"],
        "count": 1, "verified": True, "relations": ["calls"],
    }]
    assert "sentinel" not in json.dumps(result)


async def test_an_inferred_edge_is_not_verified(db):
    workspace = await add_workspace(db)
    repo = await add_repository(db, workspace, "repo")
    _, run, _ = await add_graph(db, repo, {"a": {}, "b": {}}, [("a", "b", "calls")])
    await db.execute(update(CodeGraphEdge).where(CodeGraphEdge.run_id == run.id).values(confidence="INFERRED"))
    result = await get_workspace_architecture(db, workspace_id=workspace, repository_ids=[repo.id])
    assert [row["verified"] for row in result["links"]] == [False]


async def test_missing_and_stale_repositories_make_the_map_partial(db):
    workspace = await add_workspace(db)
    ready, bare = await add_repository(db, workspace, "ready"), await add_repository(db, workspace, "bare")
    stale = await add_repository(db, workspace, "stale")
    await add_graph(db, ready, {"a": {}})
    graph_repo, _, _ = await add_graph(db, stale, {"a": {}})
    graph_repo.staleness_state = "stale"
    await db.flush()

    async def read(*ids):
        return await get_workspace_architecture(db, workspace_id=workspace, repository_ids=ids)

    assert (await read(ready.id))["status"] == "ready"
    unindexed = await read(ready.id, bare.id)
    assert (unindexed["status"], len(unindexed["files"])) == ("partial", 1)
    assert unindexed["repositories"][0] == {
        "id": bare.id, "name": "bare", "revision": None, "state": "not_indexed"}
    old = await read(stale.id)
    assert (old["status"], old["repositories"][0]["state"], len(old["files"])) == ("partial", "stale", 1)
    assert (await read(ready.id, "missing"))["status"] == "partial"
    empty = await read(bare.id)
    assert (empty["status"], empty["files"], empty["links"]) == ("partial", [], [])


async def test_omitted_rows_and_reached_limits_make_the_map_partial(db):
    workspace = await add_workspace(db)
    repo, cut = await add_repository(db, workspace, "repo"), await add_repository(db, workspace, "cut")
    await add_graph(db, repo, {"a": {}, "external": {"path": None}})
    omitted = await get_workspace_architecture(db, workspace_id=workspace, repository_ids=[repo.id])
    assert (omitted["status"], omitted["limits_reached"], len(omitted["files"])) == ("partial", [], 1)

    await add_graph(db, cut, {"a": {}, "b": {}, "c": {}}, [("b", "a", "calls"), ("c", "a", "calls")])
    limited = await get_workspace_architecture(
        db, workspace_id=workspace, repository_ids=[cut.id], limits=SnapshotLimits(nodes=2))
    assert (limited["status"], limited["limits_reached"]) == ("partial", ["node_limit"])
    assert (len(limited["files"]), len(limited["links"])) == (2, 1)


async def test_a_cut_snapshot_still_maps_late_files_and_their_dependencies(db):
    workspace = await add_workspace(db)
    repo, other = await add_repository(db, workspace, "repo"), await add_repository(db, workspace, "other-sentinel")
    nodes = {
        **{f"a{index}": {"path": "src/a.py"} for index in range(8)},
        "y": {}, "y2": {"path": "src/y.py"}, "z": {},
        "old": {"is_stale": True}, "past": {"is_current": False},
        "escape": {"path": "../escape.py"}, "drive": {"path": "C:/x.py"}, "dot": {"path": "src/./x.py"},
    }
    edges = [
        ("z", "y", "calls"), ("z", "y2", "calls"), ("z", "y", "imports"), ("y", "a0", "calls"), ("a0", "a1", "calls"),
        ("a0", "z", "contains"), ("a0", "z", "defines"), ("a0", "z", "tested_by"),
        *((key, "y", "calls") for key in ("old", "past", "escape", "drive", "dot")),
    ]
    _, run, ids = await add_graph(db, repo, nodes, edges)
    await add_graph(db, other, {"a": {}, "z": {}}, [("a", "z", "calls")])
    await db.execute(update(CodeGraphEdge).where(
        CodeGraphEdge.run_id == run.id, CodeGraphEdge.target_node_id == ids["y2"]).values(confidence="INFERRED"))
    scope = {"workspace_id": workspace, "repository_ids": [repo.id]}

    limited = await get_workspace_architecture(db, **scope, limits=SnapshotLimits(nodes=4))

    assert (limited["status"], limited["limits_reached"]) == ("partial", ["node_limit"])
    files = {row["path"]: row["id"] for row in limited["files"]}
    assert list(files) == ["src/a.py", "src/y.py", "src/z.py"]
    assert {row["repository"] for row in limited["files"]} == {repo.id}
    assert limited["links"] == [
        {"source": files["src/y.py"], "target": files["src/a.py"],
         "count": 1, "verified": True, "relations": ["calls"]},
        {"source": files["src/z.py"], "target": files["src/y.py"],
         "count": 3, "verified": False, "relations": ["calls", "imports"]},
    ]
    # Both ways of reading the same run agree on ids, counts and evidence.
    complete = await get_workspace_architecture(db, **scope)
    assert complete["limits_reached"] == []
    assert (complete["files"], complete["links"]) == (limited["files"], limited["links"])


async def test_links_have_their_own_limit_and_keep_whole_pairs(db):
    workspace = await add_workspace(db)
    repo = await add_repository(db, workspace, "repo")
    edges = [("a", "b", "calls"), ("a", "b", "imports"), ("b", "c", "calls")]
    await add_graph(db, repo, {"a": {}, "b": {}, "c": {}}, edges)
    result = await get_workspace_architecture(
        db, workspace_id=workspace, repository_ids=[repo.id], limits=SnapshotLimits(edges=1))
    assert (result["status"], result["limits_reached"], len(result["files"])) == ("partial", ["edge_limit"], 3)
    assert [(row["count"], row["relations"]) for row in result["links"]] == [(2, ["calls", "imports"])]


async def test_a_contract_link_of_a_cut_repository_is_kept_once(db, auth_user):
    workspace = await add_workspace(db)
    web, api = await add_repository(db, workspace, "web"), await add_repository(db, workspace, "api")

    def evidence(side):
        row = {"side": side, "method": "GET", "route": "/items", "line": 3, "complete": True}
        return {"node_metadata": {"http_contracts": [row]}}

    early = {f"a{index}": {} for index in range(6)}
    await add_graph(
        db, web, {**early, "z": evidence("consumer")}, [("a0", "z", "calls"), ("z", "a5", "calls")], revision="a" * 40)
    await add_graph(db, api, {"read": evidence("provider")}, revision="b" * 40)
    await add_profile(db, web, auth_user, [declaration(
        (web.id, "a" * 40), (api.id, "b" * 40), route="/items",
        consumer_path="src/z.py", consumer_line=3, consumer_operation="z",
        provider_path="src/read.py", provider_line=3, provider_operation="read",
    )])

    result = await get_workspace_architecture(
        db, workspace_id=workspace, repository_ids=[web.id, api.id], limits=SnapshotLimits(nodes=3))

    files = {row["id"]: (row["repository"], row["path"]) for row in result["files"]}
    # The contract endpoint sorts last, but it takes one of the three places instead of adding a fourth.
    assert [path for repository, path in files.values() if repository == web.id] == [
        "src/a0.py", "src/a1.py", "src/z.py"]
    links = {(files[row["source"]], files[row["target"]]): row for row in result["links"]}
    contract = links.pop(((web.id, "src/z.py"), (api.id, "src/read.py")))
    assert (contract["count"], contract["verified"], contract["relations"]) == (1, False, ["consumes"])
    assert list(links) == [((web.id, "src/a0.py"), (web.id, "src/z.py"))]
    assert len(result["links"]) == 2
