"""A failed or corrupt graph artifact never replaces the stored code graph."""

from __future__ import annotations

import json
import uuid
from pathlib import Path

import pytest
from sqlalchemy import func, select

from app.models import (
    CodeGraphNode,
    CodeGraphRepository,
    CodeGraphRun,
    CodeGraphStaleness,
    CodeRepository,
    Project,
)
from app.services.code_intelligence import indexing_run
from app.services.code_intelligence.graph_persist import CodeGraphArtifactError, _persist_code_graph_artifacts
from app.services.code_intelligence.indexing import run_code_index
from app.services.code_intelligence.repository import create_code_repository
from tests.services.code_intelligence.code_intelligence_service_support import _write_repo_fixture

_NODE = {"id": "file:a.py", "kind": "file", "label": "a.py", "path": "a.py"}
_EMPTY_GRAPH = {"nodes": [], "edges": []}

_MALFORMED_PAYLOADS = [
    pytest.param([], id="not-an-object"),
    pytest.param({"nodes": []}, id="edges-missing"),
    pytest.param({"edges": []}, id="nodes-missing"),
    pytest.param({"nodes": None, "edges": []}, id="nodes-null"),
    pytest.param({"nodes": {}, "edges": []}, id="nodes-not-a-list"),
    pytest.param({"nodes": ["a.py"], "edges": []}, id="node-not-an-object"),
    pytest.param({"nodes": [{"kind": "file"}], "edges": []}, id="node-without-id"),
    pytest.param({"nodes": [_NODE], "edges": [{"source": "file:a.py"}]}, id="edge-without-target"),
    pytest.param({**_EMPTY_GRAPH, "unresolved_references": "x"}, id="unresolved-not-a-list"),
]


async def _indexed_repository(db, tmp_path: Path) -> tuple[str, Path]:
    project = Project(id=str(uuid.uuid4()), name="graph-guard-project", is_active=True, config={})
    db.add(project)
    await db.commit()
    repo_root = tmp_path / "workspace"
    _write_repo_fixture(repo_root)
    created = await create_code_repository(
        db,
        {
            "project_id": project.id,
            "name": "graph-guard-workspace",
            "repo_root": str(repo_root),
            "provider": "local",
            "index_backend": "ripgrep",
            "semantic_backend": "regex",
            "structure_backend": "regex",
            "graph_backend": "code_graph",
        },
    )
    await run_code_index(db, repository_id=created["id"], force=True, trigger="test")
    return created["id"], repo_root


async def _published_graph(db, repository_id: str) -> dict:
    graph_repo_id, latest_run_id, state = (
        await db.execute(
            select(
                CodeGraphRepository.id, CodeGraphRepository.latest_run_id, CodeGraphRepository.staleness_state
            ).where(CodeGraphRepository.code_repository_id == repository_id)
        )
    ).one()
    nodes = await db.execute(
        select(CodeGraphNode.run_id, CodeGraphNode.external_id).where(
            CodeGraphNode.graph_repository_id == graph_repo_id, CodeGraphNode.is_current.is_(True)
        )
    )
    runs = await db.execute(
        select(CodeGraphRun.id, CodeGraphRun.status, CodeGraphRun.is_stale).where(
            CodeGraphRun.graph_repository_id == graph_repo_id
        )
    )
    staleness_rows = await db.scalar(
        select(func.count())
        .select_from(CodeGraphStaleness)
        .where(CodeGraphStaleness.graph_repository_id == graph_repo_id)
    )
    return {
        "latest_run_id": latest_run_id,
        "state": state,
        "nodes": {tuple(row) for row in nodes},
        "runs": {tuple(row) for row in runs},
        "staleness_rows": staleness_rows,
    }


async def _persist(db, repository_id: str, repo_root: Path, artifact: dict) -> dict:
    return await _persist_code_graph_artifacts(
        db=db,
        repository_id=repository_id,
        repo_root=repo_root,
        snapshot={"files": []},
        artifact=artifact,
        graph_trigger="test",
    )


async def _assert_refused(db, tmp_path: Path, artifact: dict) -> None:
    repository_id, repo_root = await _indexed_repository(db, tmp_path)
    before = await _published_graph(db, repository_id)
    assert before["nodes"]

    with pytest.raises(CodeGraphArtifactError):
        await _persist(db, repository_id, repo_root, artifact)
    await db.commit()

    assert await _published_graph(db, repository_id) == before


@pytest.mark.asyncio
@pytest.mark.parametrize("content", [b"", b'{"nodes": [', b"\xff\xfe\x00"], ids=["empty", "truncated", "not-utf8"])
async def test_unreadable_artifact_file_keeps_the_stored_graph(db, tmp_path: Path, content: bytes):
    path = tmp_path / "graph.json"
    path.write_bytes(content)
    await _assert_refused(db, tmp_path, {"graph_path": str(path)})


@pytest.mark.asyncio
async def test_missing_artifact_file_keeps_the_stored_graph(db, tmp_path: Path):
    await _assert_refused(db, tmp_path, {"graph_path": str(tmp_path / "absent.json")})


@pytest.mark.asyncio
async def test_artifact_without_payload_or_path_keeps_the_stored_graph(db, tmp_path: Path):
    await _assert_refused(db, tmp_path, {"status": "ready"})


@pytest.mark.asyncio
@pytest.mark.parametrize("payload", [*_MALFORMED_PAYLOADS, pytest.param({}, id="no-graph-keys")])
async def test_malformed_artifact_file_keeps_the_stored_graph(db, tmp_path: Path, payload):
    path = tmp_path / "graph.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    await _assert_refused(db, tmp_path, {"graph_path": str(path)})


@pytest.mark.asyncio
@pytest.mark.parametrize("payload", _MALFORMED_PAYLOADS)
async def test_malformed_inline_payload_is_not_masked_by_the_file(db, tmp_path: Path, payload):
    path = tmp_path / "graph.json"
    path.write_text(json.dumps(_EMPTY_GRAPH), encoding="utf-8")
    await _assert_refused(db, tmp_path, {"graph_payload": payload, "graph_path": str(path)})


@pytest.mark.asyncio
async def test_failure_while_writing_rows_keeps_the_stored_graph(db, tmp_path: Path):
    repository_id, repo_root = await _indexed_repository(db, tmp_path)
    before = await _published_graph(db, repository_id)
    payload = {"nodes": [_NODE, {"id": "symbol:b", "kind": "function", "line": "not-a-number"}], "edges": []}

    with pytest.raises(ValueError, match="not-a-number"):
        await _persist(db, repository_id, repo_root, {"graph_payload": payload})
    await db.commit()

    assert await _published_graph(db, repository_id) == before


@pytest.mark.asyncio
@pytest.mark.parametrize("inline", [True, False], ids=["inline", "file"])
@pytest.mark.parametrize(
    "payload", [_EMPTY_GRAPH, {**_EMPTY_GRAPH, "unresolved_references": []}], ids=["minimal", "full"]
)
async def test_valid_empty_graph_is_published(db, tmp_path: Path, payload: dict, inline: bool):
    repository_id, repo_root = await _indexed_repository(db, tmp_path)
    path = tmp_path / "graph.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    artifact = {"graph_payload": payload} if inline else {"graph_path": str(path)}

    result = await _persist(db, repository_id, repo_root, artifact)

    published = await _published_graph(db, repository_id)
    assert result["persisted_nodes"] == 0
    assert published["nodes"] == set()
    assert published["latest_run_id"] == result["graph_run_id"]
    assert published["state"] == "fresh"


@pytest.mark.asyncio
async def test_valid_artifact_file_replaces_the_stored_graph(db, tmp_path: Path):
    repository_id, repo_root = await _indexed_repository(db, tmp_path)
    path = tmp_path / "graph.json"
    path.write_text(json.dumps({"nodes": [_NODE], "edges": []}), encoding="utf-8")

    result = await _persist(db, repository_id, repo_root, {"graph_payload": {}, "graph_path": str(path)})

    published = await _published_graph(db, repository_id)
    assert published["nodes"] == {(result["graph_run_id"], "file:a.py")}


@pytest.mark.asyncio
async def test_index_run_reports_a_corrupt_artifact_as_an_error(db, tmp_path: Path, monkeypatch):
    repository_id, _repo_root = await _indexed_repository(db, tmp_path)
    before = await _published_graph(db, repository_id)
    path = tmp_path / "graph.json"
    path.write_text("{", encoding="utf-8")

    async def _corrupt_artifact(**_kwargs):
        return {"status": "ready", "graph_path": str(path)}

    monkeypatch.setattr(indexing_run, "_maybe_build_graphify_artifacts", _corrupt_artifact)
    with pytest.raises(CodeGraphArtifactError):
        await run_code_index(db, repository_id=repository_id, force=True, trigger="test")

    status, error = (
        await db.execute(
            select(CodeRepository.last_index_status, CodeRepository.last_index_error).where(
                CodeRepository.id == repository_id
            )
        )
    ).one()
    assert status == "error"
    assert error == "code_index_failed error_type=CodeGraphArtifactError"
    assert await _published_graph(db, repository_id) == before
