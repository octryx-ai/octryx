from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace

import pytest
from sqlalchemy import text

from app.models import CodeRepository
from app.services.code_intelligence import workspace_change_impact
from app.services.code_intelligence.workspace_change_impact import get_workspace_change_impact
from app.services.code_intelligence.workspace_impact import get_workspace_impact
from app.services.code_intelligence.workspace_snapshots import SnapshotLimits
from tests.services.code_intelligence.workspace_graph_support import add_graph, add_repository, add_workspace

pytestmark = pytest.mark.asyncio


def _file(name: str) -> dict:
    return {f"{name}.py": {"node_type": "file", "path": f"src/{name}.py"}}


def _paths(rows: list[dict]) -> list[str]:
    return [row["path"] for row in rows]


async def _overlapping(db, **run_fields):
    # ``b`` calls ``a``, ``shared`` calls both, and a test covers ``shared``.
    workspace = await add_workspace(db)
    repo = await add_repository(db, workspace, "repo")
    nodes = {**_file("a"), **_file("b"), **_file("shared"), "a": {}, "b": {}, "shared": {},
             "check": {"node_type": "test", "path": "tests/test_shared.py"}}
    edges = [("b", "a", "calls"), ("shared", "a", "calls"), ("shared", "b", "calls"), ("shared", "check", "tested_by")]
    await add_graph(db, repo, nodes, edges, **run_fields)
    return {"workspace_id": workspace, "repository_ids": [repo.id]}, repo


async def test_overlapping_files_share_one_load_and_equal_the_union_of_single_impacts(db, monkeypatch):
    scope, repo = await _overlapping(db)
    single = [await get_workspace_impact(db, **scope, repository_id=repo.id, path=f"src/{name}.py") for name in "ab"]
    loads = []
    join = workspace_change_impact.join_workspace

    async def counted(*args, **kwargs):
        loads.append(1)
        return await join(*args, **kwargs)

    monkeypatch.setattr(workspace_change_impact, "join_workspace", counted)
    files = [(repo.id, "rev-1", "src/b.py"), (repo.id, "rev-1", "src/a.py"), (repo.id, "rev-1", "src/b.py")]
    result = await get_workspace_change_impact(db, **scope, files=files)

    assert loads == [1]
    assert set(result) == {"workspace_id", "status", "repositories", "affected_files", "test_candidates",
                           "analyzed_files", "limits_reached", "insights"}
    assert (result["status"], result["limits_reached"]) == ("ready", [])
    # The changed file ``b`` depends on the changed file ``a``, so it is affected as well.
    assert _paths(result["affected_files"]) == ["src/b.py", "src/shared.py"]
    assert set(_paths(result["affected_files"])) == {path for one in single for path in _paths(one["affected_files"])}
    assert result["test_candidates"] == [{"repository": repo.id, "revision": "rev-1", "path": "tests/test_shared.py"}]
    assert _paths(result["analyzed_files"]) == ["src/a.py", "src/b.py"]
    assert result["repositories"][0]["loaded"]["nodes"] == 7
    assert result == await get_workspace_change_impact(db, **scope, files=files[::-1])
    json.dumps(result)


@pytest.mark.parametrize(("revision", "path"), [("old", "src/b.py"), ("rev-1", "src/missing.py")])
async def test_an_input_that_is_not_indexed_exactly_makes_the_result_partial(db, revision, path):
    scope, repo = await _overlapping(db)
    good = (repo.id, "rev-1", "src/a.py")
    result = await get_workspace_change_impact(db, **scope, files=[good, (repo.id, revision, path)])
    assert (result["status"], _paths(result["analyzed_files"])) == ("partial", ["src/a.py"])
    assert _paths(result["affected_files"]) == ["src/b.py", "src/shared.py"]

    nothing = await get_workspace_change_impact(db, **scope, files=[(repo.id, revision, path)])
    assert (nothing["status"], nothing["analyzed_files"], nothing["affected_files"]) == ("partial", [], [])


async def test_a_stale_or_unindexed_repository_is_never_ready(db):
    scope, repo = await _overlapping(db, is_stale=True)
    file = (repo.id, "rev-1", "src/a.py")
    stale = await get_workspace_change_impact(db, **scope, files=[file])
    assert (stale["status"], stale["repositories"][0]["state"]) == ("partial", "stale")

    empty = await add_repository(db, scope["workspace_id"], "unindexed")
    result = await get_workspace_change_impact(
        db, **{**scope, "repository_ids": [repo.id, empty.id]}, files=[file, (empty.id, "rev-1", "src/a.py")])
    assert (result["status"], len(result["analyzed_files"])) == ("partial", 1)
    alone = await get_workspace_change_impact(
        db, **{**scope, "repository_ids": [empty.id]}, files=[(empty.id, "rev-1", "src/a.py")])
    assert (alone["status"], alone["repositories"][0]["state"]) == ("partial", "not_indexed")


async def test_a_repository_outside_the_authorized_ids_is_not_read(db):
    scope, repo = await _overlapping(db)
    foreign = await add_repository(db, await add_workspace(db), "foreign")
    await add_graph(db, foreign, {**_file("a"), "a": {}})
    result = await get_workspace_change_impact(
        db, **{**scope, "repository_ids": [repo.id, foreign.id]},
        files=[(repo.id, "rev-1", "src/a.py"), (foreign.id, "rev-1", "src/a.py")])
    assert result["status"] == "partial"
    assert foreign.id not in json.dumps(result)


@pytest.mark.parametrize(("bounds", "reason"), [
    ({"depth": 1}, "depth_limit"), ({"max_nodes": 4}, "node_limit"), ({"max_files": 1}, "file_limit"),
])
async def test_a_bounded_walk_is_truncated_and_says_why(db, bounds, reason):
    workspace = await add_workspace(db)
    repo = await add_repository(db, workspace, "repo")
    nodes = {**_file("a"), "a": {}, "b": {}, "c": {}, "d": {}}
    await add_graph(db, repo, nodes, [("b", "a", "calls"), ("c", "b", "calls"), ("d", "c", "calls")])
    result = await get_workspace_change_impact(
        db, workspace_id=workspace, repository_ids=[repo.id], files=[(repo.id, "rev-1", "src/a.py")], **bounds)
    assert (result["status"], result["limits_reached"]) == ("truncated", [reason])
    assert "src/b.py" in _paths(result["affected_files"]) and "src/d.py" not in _paths(result["affected_files"])


async def test_a_graph_over_its_limit_is_read_around_the_changed_files(db):
    workspace = await add_workspace(db)
    repo = await add_repository(db, workspace, "repo")
    # The noise sorts before the changed file, so a plain first page would hold nothing of it.
    nodes = {**{f"a{index}": {} for index in range(12)}, **_file("z_target"), "z_target": {}, "z_caller": {}}
    await add_graph(db, repo, nodes, [("z_caller", "z_target", "calls")])
    result = await get_workspace_change_impact(
        db, workspace_id=workspace, repository_ids=[repo.id], files=[(repo.id, "rev-1", "src/z_target.py")],
        limits=SnapshotLimits(nodes=4))
    assert _paths(result["analyzed_files"]) == ["src/z_target.py"]
    assert _paths(result["affected_files"]) == ["src/z_caller.py"]
    assert (result["status"], result["limits_reached"]) == ("truncated", ["node_limit"])


async def _slow(db, scope, wanted):
    await asyncio.sleep(60)


async def _broken_query(db, scope, wanted):
    await db.execute(text("SELECT missing_column FROM missing_table"))


@pytest.mark.parametrize("insights", [_slow, _broken_query])
@pytest.mark.parametrize("revision", ["rev-1", "old"])
async def test_failing_insights_keep_the_graph_result_and_the_session(db, monkeypatch, insights, revision):
    scope, repo = await _overlapping(db)
    files = [(repo.id, revision, "src/a.py")]
    expected = await get_workspace_change_impact(db, **scope, files=files)
    assert "insights_unavailable" not in expected
    monkeypatch.setattr(workspace_change_impact, "change_insights", insights)
    monkeypatch.setattr(workspace_change_impact, "INSIGHTS_SECONDS", 0.05 if insights is _slow else 30)

    result = await get_workspace_change_impact(db, **scope, files=files)

    assert result == {**expected, "insights": [], "insights_unavailable": True}
    # The uncommitted rows of the caller are still there, and its session still works.
    assert await db.scalar(text("SELECT 1")) == 1
    assert await db.get(CodeRepository, repo.id, populate_existing=True) is repo


async def test_a_statement_that_runs_at_the_time_limit_is_not_interrupted():
    finished = []

    async def execute():
        await asyncio.sleep(0.05)
        finished.append(True)

    reads = workspace_change_impact._SettledReads(SimpleNamespace(execute=execute))
    with pytest.raises(TimeoutError):
        async with asyncio.timeout(0.01):
            await reads.execute()
    assert finished == [True]


async def test_the_number_of_files_is_bounded(db):
    scope, repo = await _overlapping(db)
    for files in ([], [(repo.id, "rev-1", f"src/{index}.py") for index in range(301)]):
        with pytest.raises(ValueError):
            await get_workspace_change_impact(db, **scope, files=files)
