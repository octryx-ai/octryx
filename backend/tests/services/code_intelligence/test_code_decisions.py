from types import SimpleNamespace as Stub
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException

from app.services import code_decisions as bridge
from app.services import mcp_code_graph_tools as tools
from tests.code_graph_queries_support import _seed_code_graph


@pytest.mark.asyncio
async def test_impact_enrichment_uses_grants_and_verifies_the_tail(db, monkeypatch):
    seed = await _seed_code_graph(db)
    owner = seed["project_id"]
    arguments = {"repository": seed["repository_id"], "node_id": seed["service_id"]}
    user = Stub(id="reader")
    monkeypatch.setattr(tools, "_readable", AsyncMock(return_value={owner}))

    async def impact(**opts):
        return await tools.mcp_code_graph_impact(db, user=user, arguments={**arguments, **opts})

    with pytest.raises(HTTPException) as denied:
        await impact(_grant_projects=[])
    assert denied.value.status_code == 404
    monkeypatch.setattr(bridge, "authorize_tool_workspace", AsyncMock(return_value=Stub(project_id=owner)))
    assert "decision_context" not in await impact(include_decisions=False)
    bridge.authorize_tool_workspace.assert_not_awaited()
    monkeypatch.setattr(bridge, "get_evidence_runtime", lambda: None)
    commit = dict(commit="a" * 40, date="2025-03-01", references=["DEMO-42"], basis="file_history")
    monkeypatch.setattr(bridge, "_history", AsyncMock(return_value=dict(commits=[commit], warnings=[])))
    title = "DEMO-42 cache policy"
    first = Stub(
        source_title=title,
        current=True,
        passages=[("rev:1", "We decided to cache because reads are slow.")],
        citation="1",
        last_span=1,
    )
    end = Stub(current=True, passages=[("rev:9", "### Update 2025-04-01\nThe cache was rolled back.")], first_span=9)
    evidence = Stub(evidence_key="rev:1", source_title=title, text="", repository=None)
    found = Stub(evidence=[Stub(workspace_id=owner, hit=Stub(evidence=evidence))], limit=8)
    monkeypatch.setattr(bridge, "scoped_evidence", AsyncMock(return_value=found))
    monkeypatch.setattr(bridge, "tail_window_keys", AsyncMock(return_value=("rev:9", "rev:9")))
    monkeypatch.setattr(bridge, "later_evidence", AsyncMock(return_value=([], [])))

    async def read(db, *, scope, evidence_key, window):
        assert scope.primary.project_id == owner and not scope.sources
        return owner, first if evidence_key == "rev:1" else end

    monkeypatch.setattr(bridge, "scoped_read", read)
    result = (await impact())["decision_context"]
    assert "read_window_gap" in result["coverage"]["limits"]
    (record,) = result["records"]
    assert {r["role"] for r in record["signals"]} == {"reason_candidate", "withdrawal"}
    end.current = False
    assert (await impact())["decision_context"]["records"] == []
    found.evidence[0].workspace_id = "other"
    assert (await impact())["decision_context"]["records"] == []
    assert (await impact(as_of="bad"))["decision_context"]["status"] != "rationale_candidates"


@pytest.mark.asyncio
async def test_stale_graph_never_uses_the_latest_checkout(monkeypatch, tmp_path):
    monkeypatch.setattr(bridge, "mirror_path", lambda _: tmp_path)
    result = await bridge._history(Stub(repo_root=str(tmp_path)), {}, {"commit_hash": "a" * 40, "is_stale": True})
    assert result == {"commits": [], "warnings": ["stale_graph"]}


def test_archive_history_requires_matching_revision_and_bytes(tmp_path, monkeypatch):
    import hashlib
    import json

    from app.services.code_intelligence import snapshot_history as archive

    sha = "a" * 40
    root = tmp_path / "project" / "repo" / sha
    root.mkdir(parents=True)
    repo = Stub(project_id="project", id="repo", provider="knowledge_snapshot", repo_root=str(root))
    monkeypatch.setattr(archive, "repository_storage_dir", lambda _: tmp_path)
    target = root / "query.sql"
    target.write_bytes(b"select 1")
    item = {"basis": "file_history", "commit": "b" * 40, "date": "2025-01-02", "references": ["OPS-2"]}
    entry = {"digest": hashlib.sha256(target.read_bytes()).hexdigest(), "history": {"commits": [item], "warnings": []}}
    (tmp_path / f"history-{sha}.json").write_text(json.dumps({"revision": sha, "files": {target.name: entry}}))
    assert archive.snapshot_history(repo, sha, target.name)["commits"] == [item]
    assert not archive.snapshot_history(repo, "b"*40, target.name)["commits"]
    target.write_bytes(b"select 2")
    assert not archive.snapshot_history(repo, sha, target.name)["commits"]
    repo.project_id = "other"
    assert archive.snapshot_revision(repo) is None
