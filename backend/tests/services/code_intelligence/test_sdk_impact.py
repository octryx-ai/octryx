"""Exercise the same evidence through SQL, agent authorization and portable graph traversal."""

import json
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException

from app.models import CodeGraphNode, CodeGraphRun, CodeRepository
from app.services import mcp_code_graph_tools as tools
from app.services.code_intelligence.graph_analytics import get_code_graph_affected
from tests.code_graph_queries_support import _seed_code_graph


@pytest.mark.asyncio
async def test_impact_evidence_and_limits(db):
    ids = await _seed_code_graph(db)
    scope = dict(db=db, repository_id=ids["repository_id"], project_id=ids["project_id"], query="service")
    result = await get_code_graph_affected(**scope)
    assert result["paths"][0]["node_ids"] == [ids["service_id"], ids["handler_id"]]
    assert result["paths"][0]["relations"] == ["calls"]
    assert result["test_candidates"][0]["node_id"] == ids["test_id"]
    assert result["test_candidates"][0]["reason"] == "tested_by"
    limited = await get_code_graph_affected(**scope, max_nodes=1)
    assert limited["limits_reached"] == ["node_limit"]
    assert limited["edges"] == limited["paths"] == []
    run = await db.get(CodeGraphRun, ids["run_id"])
    run.status = "error"
    await db.flush()
    assert (await get_code_graph_affected(**scope))["status"] == "graph_not_indexed"


@pytest.mark.asyncio
async def test_impact_ambiguous_symbol_requires_exact_choice(db):
    ids = await _seed_code_graph(db)
    scope = dict(db=db, repository_id=ids["repository_id"], project_id=ids["project_id"])
    test = await db.get(CodeGraphNode, ids["test_id"])
    test.name = "service"
    await db.flush()
    ambiguous = await get_code_graph_affected(**scope, query="service")
    assert ambiguous["status"] == "needs_clarification"
    assert len(ambiguous["candidates"]) == 2
    assert (await get_code_graph_affected(**scope, query="service", path="src/app.py"))["start_node"]["id"] == ids[
        "service_id"
    ]
    assert (await get_code_graph_affected(**scope, query="serv"))["status"] == "node_not_found"
    assert (await get_code_graph_affected(**scope, node_id="missing", query="service"))["status"] == "node_not_found"


@pytest.mark.asyncio
async def test_mcp_scope_and_payload(db, monkeypatch):
    ids = await _seed_code_graph(db)
    repo = await db.get(CodeRepository, ids["repository_id"])
    repo.remote_url = "https://internal.invalid/sentinel"
    service = await db.get(CodeGraphNode, ids["service_id"])
    service.node_metadata = {"example": "sentinel"}
    await db.flush()
    monkeypatch.setattr(tools, "_readable", AsyncMock(return_value={ids["project_id"]}))
    args = {"repository": repo.id, "query": "service"}
    for fn in (tools.mcp_code_graph_search, tools.mcp_code_graph_impact):
        response = await fn(db, user=None, arguments=args)
        assert response["status"] == "ready"
        assert "sentinel" not in json.dumps(response)
        assert "repo_root" not in json.dumps(response)
        with pytest.raises(HTTPException) as exc:
            await fn(db, user=None, arguments={**args, "project_id": ids["other_project_id"]})
        assert exc.value.status_code == 404
    file_result = await tools.mcp_code_graph_impact(db, user=None, arguments={"repository": repo.id, "path": "src/app.py"})
    assert ids["service_id"] in file_result["seed_ids"]
    assert set(file_result["seed_ids"]) == {row["id"] for row in file_result["seed_nodes"]}
    assert "sentinel" not in json.dumps(file_result)
    repo.config_json = {"operation_policy": {"read": False}}
    await db.flush()
    assert (await tools.mcp_code_graph_summary(db, user=None, arguments={}))["repositories"] == []
    with pytest.raises(HTTPException) as exc:
        await tools.mcp_code_graph_impact(db, user=None, arguments=args)
    assert exc.value.status_code == 403


def test_resource_extraction_is_shared_and_keeps_values_out(tmp_path):
    from octryx_code_intelligence import Snapshot

    from app.services.code_intelligence.graph_extractor import build_native_code_graph_payload
    from app.services.code_intelligence.indexing_snapshot import _build_snapshot

    files = {"env/app.properties": "config=/opt/conf/base.ini\npassword=sentinel-secret", "conf/base.ini": "key=value"}
    for path, text in files.items():
        file = tmp_path / path
        file.parent.mkdir(exist_ok=True)
        file.write_text(text)
    (tmp_path / "alias.ini").symlink_to(tmp_path / "conf/base.ini")
    snapshot = _build_snapshot(
        tmp_path,
        capabilities={},
        index_backend="native",
        semantic_backend="regex",
        structure_backend="regex",
        graph_backend="code_graph",
    )
    assert snapshot["files"] == []
    assert len(snapshot["graph_resources"]) == 2
    native = build_native_code_graph_payload(repo_root=tmp_path, snapshot=snapshot)
    portable = Snapshot.from_files("repo", "rev", files).impact(path="conf/base.ini")
    runtime = [edge for edge in native["edges"] if edge["kind"] == "runtime_reference"]
    assert len(runtime) == len(portable["edges"]) == 1
    assert runtime[0]["confidence"] == portable["edges"][0]["confidence"] == "INFERRED"
    assert len([edge for edge in native["edges"] if edge["kind"]=="defines"])==3
    assert "sentinel-secret" not in json.dumps([native, portable, snapshot])


def test_bom_does_not_erase_python_symbols(tmp_path):
    from app.services.code_intelligence.graph_extractor import build_native_code_graph_payload

    (tmp_path / "a.py").write_text("def run(): pass\n", encoding="utf-8-sig")
    payload = build_native_code_graph_payload(
        repo_root=tmp_path, snapshot={"files": [{"path": "a.py", "language": "python"}]}
    )
    assert any(n["label"] == "run" for n in payload["nodes"])


@pytest.mark.asyncio
async def test_file_impact_starts_at_declarations_and_respects_budget(db):
    ids = await _seed_code_graph(db)
    scope = dict(db=db, repository_id=ids["repository_id"], project_id=ids["project_id"], path="src/app.py")
    handler = await db.get(CodeGraphNode, ids["handler_id"])
    handler.path = "src/caller.py"
    await db.flush()
    result = await get_code_graph_affected(**scope)
    assert any(p["node_ids"] == [ids["service_id"], handler.id] for p in result["paths"])
    assert ids["service_id"] in result["seed_ids"]
    assert ids["service_id"] not in [row["id"] for row in result["affected_nodes"]]
    limited = await get_code_graph_affected(**scope, max_nodes=1)
    assert limited["seed_ids"] == [limited["start_node"]["id"]]
    assert "seed_limit" in limited["limits_reached"]
