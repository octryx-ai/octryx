"""Only an effective per-repository change should refresh an otherwise unchanged graph."""

import json

import pytest
from sqlalchemy import select

from app.models import CodeGraphRepository
from app.services.code_intelligence.indexing import run_code_index
from tests.services.code_intelligence.resource_diagnostics_support import _create_repository


def _entry():
    return {
        "config": {
            "version": 1,
            "schemas": [{"source": "base", "anchor": "patch.sql", "dialect": "postgres"}],
            "profiles": [
                {"name": name, "roots": {"/etc/app": name}, "mounts": [], "volumes": {}}
                for name in ("one", "two")
            ],
        },
        "profile": "one",
        "schemas": {"base": "CREATE TABLE item(label text); -- operator-only"},
        "sql_plan": {"version": 1, "databases": [{"migrations": ["patch.sql"]}]},
    }


@pytest.mark.asyncio
async def test_index_reuses_only_matching_external_inputs(db, tmp_path, monkeypatch):
    scope, root = await _create_repository(db, tmp_path)
    key = scope["repository_id"]
    registry = tmp_path / "registry.json"
    monkeypatch.setenv("OCTRYX_CODE_GRAPH_INPUTS", str(registry))
    (root / "patch.sql").write_text("CREATE INDEX ix ON item(label);")
    (root / "app.ini").write_text("file=/etc/app/options.json")
    for label in ("one", "two"):
        (root / label).mkdir()
        (root / label / "options.json").write_text("{}")
    entries = {}

    async def index(status):
        registry.write_text(json.dumps({"version": 1, "repositories": entries}))
        result = await run_code_index(db, repository_id=key, trigger="knowledge_sync")
        assert result["status"] == status
        artifact = result["snapshot"]["artifacts"]["code_graph"]
        assert "operator-only" not in json.dumps(artifact)
        assert artifact["persistence"]["status"] == "ready"
        return artifact["graph_payload"]

    await index("indexed")
    entries[key] = _entry()
    first = await index("indexed")
    virtual = [n for n in first["nodes"] if n.get("path", "").startswith("_external_sql/")]
    assert {n["kind"] for n in virtual} >= {"table", "column", "file"}
    assert all(n["metadata"]["external_schema"] and "content_sha256" not in n["metadata"] for n in virtual)
    assert any(e["kind"] == "indexes" for e in first["edges"])
    assert any(e["kind"] == "runtime_reference" and "one/options.json" in e["target"] for e in first["edges"])
    entries["other"] = _entry()
    await index("cached")
    from app.services.code_intelligence.storage_runtime import _latest_snapshot_path

    latest = _latest_snapshot_path(key)
    for field, bad_value in (("persistence", "failed"), ("graph_payload", "wrong")):
        snapshot = json.loads(latest.read_text())
        graph = snapshot["artifacts"]["code_graph"]
        graph[field]["status" if field == "persistence" else "external_digest"] = bad_value
        latest.write_text(json.dumps(snapshot))
        await index("indexed")
    entries[key]["profile"] = "two"
    second = await index("indexed")
    assert any(e["kind"] == "runtime_reference" and "two/options.json" in e["target"] for e in second["edges"])
    entries[key]["schemas"]["base"] = "CREATE TABLE item(other text);"
    third = await index("indexed")
    assert third["resource_diagnostics"]["unresolved_sql_count"] > 0
    graph = await db.scalar(select(CodeGraphRepository).where(CodeGraphRepository.code_repository_id == key))
    previous = graph.latest_run_id
    entries[key]["schemas"]["base"] = "broken"
    with pytest.raises(ValueError):
        await index("indexed")
    await db.refresh(graph)
    assert graph.latest_run_id == previous
    del entries[key]
    assert "external_digest" not in await index("indexed")
    await index("cached")


@pytest.mark.asyncio
async def test_knowledge_refresh_rechecks_external_ddl_on_identical_commit(db, tmp_path, monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from app.models import CodeRepository
    from app.models.project.knowledge_code_files import KnowledgeCodeFile
    from app.services import snapshot_graph
    from tests.services.code_intelligence.test_snapshot_graph_session import REVISION, _committed_run

    source, run = await _committed_run(db)
    repo = CodeRepository(
        project_id=source.project_id, name="sample", repo_root="", provider="knowledge_snapshot",
        config_json={"central_source": {"connector_id": source.id}}, graph_backend="native",
        index_backend="ripgrep", semantic_backend="regex", structure_backend="regex",
    )
    entry = SimpleNamespace(path="patch.sql", blob_sha="b" * 40, skip=None, data=b"CREATE INDEX ix ON item(label);")
    db.add_all([repo, KnowledgeCodeFile(
        project_id=source.project_id, connector_id=source.id, path=entry.path, path_digest="c" * 64,
        commit_sha=REVISION, last_seen_commit=REVISION, blob_sha=entry.blob_sha, revision_id=run.id,
    )])
    await db.commit()
    connector = SimpleNamespace(commit=REVISION, graph_entries=[entry], graph_histories=AsyncMock(return_value={}))
    monkeypatch.setattr(snapshot_graph, "repository_storage_dir", lambda _: tmp_path)
    registry = tmp_path / "operator.json"
    monkeypatch.setenv("OCTRYX_CODE_GRAPH_INPUTS", str(registry))
    entries = {repo.id: _entry()}

    async def refresh():
        registry.write_text(json.dumps({"version": 1, "repositories": entries}))
        return await snapshot_graph.refresh_snapshot_graph(db, source.id, connector)

    assert await refresh()
    assert not await refresh()
    from pathlib import Path

    (Path(repo.repo_root) / entry.path).unlink()
    Path(repo.repo_root).rmdir()
    assert await refresh()
    entries[repo.id]["schemas"]["base"] = "CREATE TABLE item(other text);"
    assert await refresh()
    assert not await refresh()
    entries.clear()
    assert await refresh()
    assert connector.graph_histories.await_count == 4
    registry.write_text("invalid")
    assert not await snapshot_graph.refresh_snapshot_graph(db, source.id, connector)
    assert repo.last_index_status == "error"


@pytest.mark.asyncio
async def test_invalid_operator_file_reports_staleness_without_breaking_reads(db, tmp_path, monkeypatch):
    from app.services.code_intelligence.graph_sync import load_graph_staleness_warnings

    scope, root = await _create_repository(db, tmp_path)
    monkeypatch.setenv("OCTRYX_CODE_GRAPH_INPUTS", str(tmp_path / "private-missing.json"))
    status = await load_graph_staleness_warnings(db=db, repository_id=scope["repository_id"], repo_root=root)
    assert status["state"] == "stale" and status["warnings"]
    assert "private-missing" not in json.dumps(status)
