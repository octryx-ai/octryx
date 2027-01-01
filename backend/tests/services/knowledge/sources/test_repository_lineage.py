"""A filename alone cannot identify a repository, revision or last successful import."""

from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app.models.project.knowledge_source_sync import KnowledgeSourceConnector
from app.models.runtime.code_intelligence import CodeRepository
from app.services.knowledge.runtime import get_evidence_runtime
from app.services.knowledge.sources.sync.git_run import record_git_run
from app.services.knowledge.structured.evidence_mentions import source_map
from app.tools.knowledge_evidence.search import KnowledgeSearchTool
from tests.knowledge_evidence_seed_support import tool_context
from tests.services.knowledge.structured.structured_graph_support import seed_config_repository
from tests.services.knowledge.structured.test_structured_graph_report import _workspace


@pytest.mark.parametrize("second_commit", ["a" * 40, "b" * 40])
async def test_map_and_agent_identify_the_same_path_in_two_repositories(db, second_commit):
    user, auth, _, _ = await _workspace(db)
    files = {"src/example.py": "def unique_marker():\n    return True\n"}
    expected = {}
    for name in ("first", "second"):
        commit = "a" * 40 if name == "first" else second_commit
        revisions = await seed_config_repository(db, get_evidence_runtime(), auth, connector_key=name,
                                                repo=name, files=files, commit=commit)
        source = await db.scalar(select(KnowledgeSourceConnector).where(KnowledgeSourceConnector.connector_key == name))
        repo = CodeRepository(project_id=auth.project_id, name=name, repo_root="/example",
                              config_json={"central_source": {"connector_id": source.id}},
                              last_indexed_commit="c" * 40)
        db.add(repo)
        await db.flush()
        expected[revisions["src/example.py"]] = (source.id, repo.id, commit)
    context = tool_context(user_id=user.id, project_id=auth.project_id, project_ids=[auth.project_id], db=db)
    page = await source_map(db, auth, "unique_marker", "", "", 1)
    result = await KnowledgeSearchTool().execute({"query": "unique_marker"}, context)
    for rows in (page["items"], result["evidence"]):
        assert {hit["revision_id"] for hit in rows} == set(expected)
        for hit in rows:
            origin = hit["repository"]
            assert origin["path"] == "src/example.py"
            assert (origin["connector_id"], origin["repository_id"], origin["commit"]) == expected[hit["revision_id"]]
            assert origin["last_indexed_commit"] == "c" * 40


@pytest.mark.parametrize("state,failures", [("budget_exhausted", 0), ("failed", 0), ("completed", 1)])
async def test_an_incomplete_pass_does_not_replace_the_last_clean_commit(db, state, failures):
    _, auth, _, _ = await _workspace(db)
    source = await db.scalar(select(KnowledgeSourceConnector).where(
        KnowledgeSourceConnector.project_id == auth.project_id, KnowledgeSourceConnector.kind == "git_repository"
    ))
    source.scope = {**source.scope, "head_commit": "a" * 40}
    source.cursor = {"last_pass_failures": failures}
    await db.commit()
    run = SimpleNamespace(state=state, report={"pass_completed": state == "completed"})
    connector = SimpleNamespace(commit="b" * 40, item_paths=())
    await record_git_run(db, connector_id=source.id, run=run, connector=connector)
    assert source.scope["head_commit"] == "a" * 40
    assert run.report["repository"]["partial"]
    assert run.report["repository"]["last_complete_commit"] == "a" * 40


async def test_missing_paths_retire_only_after_a_complete_pass_and_replay_is_idempotent(db):
    from app.models.project.knowledge_code_files import KnowledgeCodeFile

    _, auth, _, _ = await _workspace(db)
    await seed_config_repository(
        db, get_evidence_runtime(), auth, connector_key="paths", repo="paths",
        files={"keep.py": "value = 1", "gone.py": "value = 2"},
    )
    source = await db.scalar(select(KnowledgeSourceConnector).where(KnowledgeSourceConnector.connector_key == "paths"))
    rows = select(KnowledgeCodeFile.path).where(KnowledgeCodeFile.connector_id == source.id)
    connector = SimpleNamespace(commit="b" * 40, item_paths=("keep.py",))
    for completed in (False, True, True):
        run = SimpleNamespace(
            state="completed" if completed else "budget_exhausted", report={"pass_completed": completed},
        )
        await record_git_run(db, connector_id=source.id, run=run, connector=connector)
        assert sorted(await db.scalars(rows)) == (["keep.py"] if completed else ["gone.py", "keep.py"])
        if completed:
            assert source.scope["head_commit"] == "b" * 40
