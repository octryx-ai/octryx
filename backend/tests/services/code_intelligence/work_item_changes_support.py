"""A Work Item leads to exactly the recorded commits and current files that name it, and to nothing similar."""

from __future__ import annotations

import hashlib
import json
from types import SimpleNamespace

import pytest

from app.models import CodeGraphFile, WorkItem
from app.services.code_intelligence.work_item_changes import get_work_item_changes
from tests.knowledge_evidence_seed_support import seed_member
from tests.services.code_intelligence.workspace_graph_support import add_graph, add_repository, add_workspace

pytestmark = pytest.mark.asyncio

HEAD, OTHER_HEAD, OLD, MERGE = "a" * 40, "b" * 40, "c" * 40, "d" * 40


def _row(commit, *references, date="2026-01-02", basis="file_history"):
    return {"commit": commit, "date": date, "basis": basis, "references": list(references)}


def _merge(commit, *references, date="2026-01-03"):
    return _row(commit, *references, date=date, basis="first_parent")


async def _archive(db, storage, workspace, name, revision, files, **fields):
    # ``files`` names the history rows of each path. The rows of a merge go into the lineage.
    repo = await add_repository(db, workspace, name, provider="knowledge_snapshot", **fields)
    repo.repo_root = str(storage / repo.id / workspace / repo.id / revision)
    graph_repo, run, _ = await add_graph(
        db, repo, {path: {"node_type": "file", "path": path} for path in files}, revision=revision)
    records = {}
    for path, rows in files.items():
        digest = hashlib.sha256(path.encode()).hexdigest()
        db.add(CodeGraphFile(run_id=run.id, graph_repository_id=graph_repo.id, file_path=path, file_hash=digest))
        records[path] = {"digest": digest, "history": {
            "commits": [row for row in rows if row["basis"] == "file_history"], "warnings": [],
            "lineage": [row for row in rows if row["basis"] == "first_parent"], "lineage_complete": True}}
    _write(storage, repo, revision, {"revision": revision, "files": records})
    await db.flush()
    return repo


def _index(storage, repo, revision):
    return storage / repo.id / f"history-{revision}.json"


def _write(storage, repo, revision, data):
    _index(storage, repo, revision).parent.mkdir(exist_ok=True)
    _index(storage, repo, revision).write_text(json.dumps(data))


async def _item(db, workspace, key="APP-21", *, kind="jira", instance="one", url=None):
    item = WorkItem(project_id=workspace, source_type=kind, source_instance=f"{instance}-{workspace}",
                    source_key=key, source_url=url, title="Private title")
    db.add(item)
    await db.flush()
    return item


async def _seed(db):
    workspace = await add_workspace(db)
    return workspace, SimpleNamespace(id=await seed_member(db, workspace_id=workspace, role="viewer"))


async def _changes(db, workspace, user, *repos, key="APP-21"):
    return await get_work_item_changes(
        db, user, workspace_id=workspace, repository_ids=[repo.id for repo in repos], work_item_key=key)


def _evidence(result):
    return {row["id"]: row["evidence"] for row in result["repositories"]}
