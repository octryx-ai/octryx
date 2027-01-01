"""The optional graph refresh must not affect the committed source sync or its caller."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

from sqlalchemy import select

from app.models import CodeRepository, KnowledgeSourceConnector
from app.models.project.knowledge_code_files import KnowledgeCodeFile
from app.models.project.knowledge_source_sync import KnowledgeSourceSyncRun
from app.services import snapshot_graph
from tests.knowledge_evidence_seed_support import seed_workspace

REVISION = "a" * 40


async def _committed_run(db):
    project = await seed_workspace(db)
    source = KnowledgeSourceConnector(
        project_id=project, connector_key="source", kind="git_repository", scope={"head_commit": REVISION},
    )
    db.add(source)
    await db.flush()
    run = KnowledgeSourceSyncRun(project_id=project, connector_id=source.id, state="completed")
    db.add(run)
    await db.commit()
    return source, run


async def test_refresh_failure_rolls_back_only_graph_writes_and_leaves_source_rows_readable(db, monkeypatch):
    source, run = await _committed_run(db)
    attempted = []

    async def failing_refresh(session, connector_id, connector):
        row = await session.get(KnowledgeSourceConnector, connector_id)
        row.state = "paused"
        await session.flush()
        attempted.append(session)
        raise ValueError("indexing failed")

    monkeypatch.setattr(snapshot_graph, "refresh_snapshot_graph", failing_refresh)
    await snapshot_graph.after_knowledge_sync(db, source.id, None)
    assert run.state == "completed" and source.state == "active"
    assert len(attempted) == 1 and attempted[0] is not db
    assert not db.in_transaction()
    assert await db.scalar(select(KnowledgeSourceConnector.state).where(
        KnowledgeSourceConnector.id == source.id
    )) == "active"


async def test_successful_refresh_commits_in_its_own_session_on_the_source_database(db, monkeypatch, tmp_path):
    source, run = await _committed_run(db)
    repo = CodeRepository(
        project_id=source.project_id, name="source", repo_root="", provider="knowledge_snapshot",
        config_json={"central_source": {"connector_id": source.id}}, graph_backend="native",
    )
    entry = SimpleNamespace(path="src/main.py", blob_sha="b" * 40, skip=None, data=b"value = 1")
    db.add_all([repo, KnowledgeCodeFile(
        project_id=source.project_id, connector_id=source.id, path=entry.path, path_digest="c" * 64,
        commit_sha=REVISION, last_seen_commit=REVISION, blob_sha=entry.blob_sha, revision_id=run.id,
    )])
    await db.commit()
    connector = SimpleNamespace(commit=REVISION, graph_entries=[entry], graph_histories=AsyncMock(return_value={}))
    indexed = AsyncMock(return_value={"snapshot": {"artifacts": {"code_graph": {"persistence": {"status": "ready"}}}}})
    monkeypatch.setattr(snapshot_graph, "repository_storage_dir", lambda _: tmp_path)
    monkeypatch.setattr(snapshot_graph, "run_code_index", indexed)
    await snapshot_graph.after_knowledge_sync(db, source.id, connector)
    indexed.assert_awaited_once()
    assert indexed.await_args.args[0] is not db
    assert run.state == "completed" and not db.in_transaction()
    await db.refresh(repo)
    assert repo.last_indexed_commit == REVISION
    assert (tmp_path / source.project_id / repo.id / REVISION / entry.path).read_bytes() == entry.data
