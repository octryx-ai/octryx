from __future__ import annotations

import hashlib
import json

import pytest

from app.models import CodeGraphFile
from app.services.code_intelligence import change_evidence as evidence
from app.services.code_intelligence import snapshot_history, storage_runtime
from app.services.code_intelligence.change_evidence import change_evidence
from app.services.code_intelligence.workspace_scope import load_workspace_scope
from tests.services.code_intelligence.workspace_graph_support import add_graph, add_repository, add_workspace

pytestmark = pytest.mark.asyncio

APP, DEPLOY, OLD = "a" * 40, "d" * 40, "b" * 40
INDEX_SQL = "CREATE INDEX IF NOT EXISTS by_label ON app.task (label);\n"


@pytest.fixture(autouse=True)
def storage(tmp_path, monkeypatch):
    monkeypatch.setattr(storage_runtime, "_CODE_INTELLIGENCE_DIR", tmp_path)
    return tmp_path


def _commit(commit: str, ticket: str, **fields) -> dict:
    return {"commit": commit, "date": "2026-01-02", "basis": "file_history", "references": [ticket], **fields}


async def _archive(db, storage, workspace, name, revision, files: dict[str, tuple[str, list[dict]]]):
    # Publish a snapshot repository: its files on disk, its trusted history index and its graph.
    repo = await add_repository(db, workspace, name, provider="knowledge_snapshot")
    root = storage / repo.id / workspace / repo.id / revision
    records = {}
    for path, (text, commits) in files.items():
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
        digest = hashlib.sha256(text.encode()).hexdigest()
        records[path] = {"digest": digest, "history": {"commits": commits, "warnings": []}}
    (storage / repo.id / f"history-{revision}.json").write_text(json.dumps({"revision": revision, "files": records}))
    repo.repo_root = str(root)
    nodes = {path: {"node_type": "file", "path": path} for path in files}
    graph_repo, run, _ = await add_graph(db, repo, nodes, revision=revision)
    for path, (text, _) in files.items():
        db.add(CodeGraphFile(
            run_id=run.id, graph_repository_id=graph_repo.id, file_path=path, size_bytes=len(text.encode()),
            line_count=len(text.split("\n")), file_metadata={"content_sha256": records[path]["digest"]}))
    await db.flush()
    return repo, root


async def _scope(db, workspace, *repos):
    return await load_workspace_scope(db, workspace_id=workspace, repository_ids=[repo.id for repo in repos])


def _found(rows, kind, repository=None):
    return [(row["path"], row["code"]) for row in rows
            if row["kind"] == kind and repository in (None, row["repository"])]


async def test_history_separates_the_revision_from_earlier_commits(db, storage):
    workspace = await add_workspace(db)
    commits = [_commit(APP, "OPS-2", subject="OPS-2 add index because reads are slow"),
               _commit(OLD, "OPS-1", subject="OPS-1 set password=hunter2 to avoid prompts")]
    repo, root = await _archive(db, storage, workspace, "app", APP, {"db/change.sql": (INDEX_SQL, commits)})
    scope, wanted = await _scope(db, workspace, repo), {(repo.id, APP, "db/change.sql")}

    rows = await change_evidence(db, scope, wanted, [])
    assert _found(rows, "history") == [("db/change.sql", "change_at_revision"), ("db/change.sql", "earlier_change")]
    assert _found(rows, "decision") == [("db/change.sql", "rationale_at_revision")]
    assert [row["ticket"] for row in rows if row["kind"] == "history"] == ["OPS-2", "OPS-1"]
    assert [code for _, code in _found(rows, "check")] == ["sql_index", "sql_migration", "regression"]
    assert "hunter2" not in json.dumps(rows)

    # Changed bytes match neither the history index nor the graph, so only the path is left as evidence.
    (root / "db/change.sql").write_text("SELECT 1;\n", encoding="utf-8")
    rows = await change_evidence(db, scope, wanted, [])
    assert _found(rows, "history") == [("db/change.sql", "history_unavailable")]
    assert _found(rows, "check") == [("db/change.sql", "regression")]


async def _linked(db, storage, commit):
    workspace = await add_workspace(db)
    app, _ = await _archive(db, storage, workspace, "app", APP, {
        "db/change.sql": (INDEX_SQL, [_commit(APP, "OPS-2"), _commit(OLD, "OPS-1")]),
        "src/other.py": ("x = 1\n", [_commit("c" * 40, "OPS-9")])})
    deploy, _ = await _archive(db, storage, workspace, "deploy", DEPLOY, {"app.yaml": ("ref: x\n", [])})
    link = {"kind": "revision_link", "repository": deploy.id, "revision": DEPLOY, "path": "app.yaml",
            "code": "pin", "related_repository": app.id, "commit": commit}
    return workspace, app, deploy, link


@pytest.mark.parametrize(("commit", "code", "checks"), [
    (APP, "change_at_revision", ["sql_index", "sql_migration", "regression"]),
    # The text at the older commit is unknown, so the index in the current text is not attributed to it.
    (OLD, "earlier_change", ["regression"]),
])
async def test_a_link_leads_to_the_files_its_commit_changed(db, storage, commit, code, checks):
    workspace, app, deploy, link = await _linked(db, storage, commit)
    scope = await _scope(db, workspace, app, deploy)
    rows = await change_evidence(db, scope, {(deploy.id, DEPLOY, "app.yaml")}, [link])

    (lead,) = [row for row in rows if row["kind"] == "history"]
    assert (lead["repository"], lead["path"], lead["code"]) == (app.id, "db/change.sql", code)
    assert (lead["commit"], lead["related_repository"], lead["related_path"]) == (commit, deploy.id, "app.yaml")
    assert _found(rows, "check", app.id) == [("db/change.sql", item) for item in checks]
    assert _found(rows, "check", deploy.id) == [("app.yaml", "deployment_pin"), ("app.yaml", "configuration")]


async def test_a_changed_source_points_to_the_file_that_pins_it(db, storage):
    workspace, app, deploy, link = await _linked(db, storage, OLD)
    scope = await _scope(db, workspace, app, deploy)
    rows = await change_evidence(db, scope, {(app.id, APP, "src/other.py")}, [link])
    (pin,) = [row for row in rows if row["code"] == "deployment_pin"]
    assert (pin["repository"], pin["path"], pin["related_repository"]) == (deploy.id, "app.yaml", app.id)


async def test_repositories_outside_the_scope_are_never_read(db, storage):
    workspace, app, deploy, link = await _linked(db, storage, APP)
    scope = await _scope(db, workspace, deploy)
    wanted = {(deploy.id, DEPLOY, "app.yaml"), (app.id, APP, "db/change.sql")}
    assert app.id not in json.dumps(await change_evidence(db, scope, wanted, [link]))


async def test_only_evidenced_revision_returns_history_without_current_checks(db, storage):
    workspace, app, _, _ = await _linked(db, storage, APP)
    scope = await _scope(db, workspace, app)
    wanted = {(app.id, OLD, "db/change.sql"), (app.id, APP, "missing.py"), (app.id, APP, "../app.yaml")}
    rows = await change_evidence(db, scope, wanted, [])
    assert [(r["kind"], r["revision"], r["path"], r["ticket"]) for r in rows] == [
        ("history", OLD, "db/change.sql", "OPS-1")
    ]
    assert not await change_evidence(db, scope, {(app.id, "9" * 40, "db/change.sql")}, [])


async def test_a_repository_without_a_managed_snapshot_reports_the_gap(db, storage):
    workspace = await add_workspace(db)
    repo = await add_repository(db, workspace, "plain")
    paths = ["src/a.py", "src/b.py"]
    await add_graph(db, repo, {path: {"node_type": "file", "path": path} for path in paths})
    scope = await _scope(db, workspace, repo)
    rows = await change_evidence(db, scope, {(repo.id, "rev-1", path) for path in paths}, [])
    (gap,) = [row for row in rows if row["kind"] == "history"]
    assert (gap["code"], gap["count"]) == ("history_unavailable", 2)
    assert _found(rows, "check") == [(path, "regression") for path in paths]


async def test_history_reads_are_bounded_and_say_so(db, storage, monkeypatch):
    workspace, app, _, _ = await _linked(db, storage, APP)
    monkeypatch.setattr(evidence, "MAX_HISTORY_FILES", 1)
    scope = await _scope(db, workspace, app)
    wanted = {(app.id, APP, "db/change.sql"), (app.id, APP, "src/other.py")}
    rows = await change_evidence(db, scope, wanted, [])
    assert _found(rows, "history")[-1] == ("src/other.py", "history_limit")


async def test_limits_are_reported_for_each_repository(db, storage, monkeypatch):
    workspace, app, deploy, link = await _linked(db, storage, APP)
    monkeypatch.setattr(evidence, "MAX_HISTORY_FILES", 0)
    monkeypatch.setattr(evidence, "MAX_LINKED_COMMITS", 0)
    scope = await _scope(db, workspace, app, deploy)
    wanted = {(app.id, APP, "db/change.sql"), (app.id, APP, "src/other.py"), (deploy.id, DEPLOY, "app.yaml")}
    back = {**link, "repository": app.id, "revision": APP, "path": "src/other.py",
            "related_repository": deploy.id, "commit": DEPLOY}
    rows = await change_evidence(db, scope, wanted, [link, back])
    counts = {(row["code"], row["repository"]): row["count"] for row in rows if row["kind"] == "history"}
    assert counts == {("history_limit", app.id): 2, ("history_limit", deploy.id): 1,
                      ("linked_history_limit", app.id): 1, ("linked_history_limit", deploy.id): 1}


async def test_a_merge_commit_comes_before_a_full_file_history(db, storage):
    workspace = await add_workspace(db)
    commits = [_commit(str(index) * 40, f"OPS-{index}", subject=f"OPS-{index} change") for index in range(1, 6)]
    repo, _ = await _archive(db, storage, workspace, "app", APP, {"src/a.py": ("x = 1\n", commits)})
    index = storage / repo.id / f"history-{APP}.json"
    data = json.loads(index.read_text())
    data["files"]["src/a.py"]["history"]["lineage"] = [
        {"commit": APP, "date": "2026-01-03", "basis": "first_parent", "references": ["OPS-9"]},
        {"commit": "1" * 40, "date": "2026-01-02", "basis": "first_parent", "references": []}]
    index.write_text(json.dumps(data))

    rows = await change_evidence(db, await _scope(db, workspace, repo), {(repo.id, APP, "src/a.py")}, [])
    history = [row for row in rows if row["kind"] == "history"]
    assert [row["ticket"] for row in history] == ["OPS-9", "OPS-1", "OPS-2", "OPS-3", "OPS-4"]
    assert history[0]["code"] == "change_at_revision"
    # The lineage row of a known commit does not hide its subject.
    assert history[1]["subject"] == "OPS-1 change"


async def test_a_request_parses_each_history_index_once(db, storage, monkeypatch):
    workspace, app, deploy, link = await _linked(db, storage, APP)
    scope = await _scope(db, workspace, app, deploy)
    wanted = {(deploy.id, DEPLOY, "app.yaml"), (app.id, APP, "db/change.sql"), (app.id, APP, "src/other.py"),
              (app.id, OLD, "db/change.sql")}
    parsed = []
    parse = snapshot_history._parse_index
    monkeypatch.setattr(snapshot_history, "_parse_index", lambda path: parsed.append(path) or parse(path))
    plain = await change_evidence(db, scope, wanted, [link])
    parsed.clear()
    with snapshot_history.history_cache():
        assert await change_evidence(db, scope, wanted, [link]) == plain
    assert len(parsed) == len(set(parsed)) == 2


async def test_the_history_cache_bounds_the_total_and_does_not_retry(tmp_path, monkeypatch):
    first, second, broken = (tmp_path / name for name in ("a.json", "b.json", "c.json"))
    first.write_text('{"a": 1}')
    second.write_text('{"b": 2}')
    broken.write_text("[]")
    monkeypatch.setattr(snapshot_history, "MAX_TOTAL_INDEX_BYTES", 10)
    with snapshot_history.history_cache():
        assert snapshot_history.load_history_index(first) is snapshot_history.load_history_index(first)
        for path in (second, broken):
            with pytest.raises(ValueError):
                snapshot_history.load_history_index(path)
        broken.write_text("{}")
        with pytest.raises(ValueError):
            snapshot_history.load_history_index(broken)
    # Another request starts with nothing.
    assert snapshot_history.load_history_index(second) == {"b": 2}
    monkeypatch.setattr(snapshot_history, "MAX_INDEX_BYTES", 5)
    with pytest.raises(ValueError):
        snapshot_history.load_history_index(second)


@pytest.mark.parametrize("same", [False, True])
async def test_checks_require_matching_bytes_when_text_is_missing(db, storage, monkeypatch, same):
    from app.services.code_intelligence import change_evidence as adapter

    workspace, app, _, _ = await _linked(db, storage, APP)
    scope = await _scope(db, workspace, app)

    async def commits(*args):
        return [dict(commit=OLD, basis="first_parent", checks=["sql_index"], same_content=same)]

    async def no_text(*args):
        return {}

    monkeypatch.setattr(adapter, "_commits", commits)
    monkeypatch.setattr(adapter, "_texts", no_text)
    rows = await change_evidence(db, scope, {(app.id, APP, "db/change.sql")}, [])
    assert any(row["code"] == "sql_index" for row in rows) is same
