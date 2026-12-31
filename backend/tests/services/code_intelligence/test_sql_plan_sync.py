"""A root SQL plan the scan omits must end the cached state, so the next index run rejects it."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from octryx_code_intelligence.sql_manifest import SQL_PLAN_PATH, load_sql_plan

from app.services.code_intelligence import graph_sync, indexing_run, storage_search
from app.services.code_intelligence.graph_extractor import build_native_code_graph_payload
from app.services.code_intelligence.graph_sync import build_repository_file_manifest
from app.services.code_intelligence.indexing_snapshot import _build_snapshot

FILES = {
    "db/base.sql": "CREATE TABLE app.task (id integer);",
    "db/patch.sql": "ALTER TABLE app.task ADD label text;",
}
PLAN = json.dumps({"version": 1, "databases": [{"baseline": ["db/base.sql"], "migrations": ["db/patch.sql"]}]})
OMITTED = ["symlink", "dangling", "oversized"]


def _write(root: Path, files: dict[str, str]) -> None:
    for path, text in files.items():
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")


def _omit_plan(monkeypatch, root: Path, kind: str) -> None:
    plan, outside = root / SQL_PLAN_PATH, root.parent / "outside.json"
    plan.unlink(missing_ok=True)
    if kind == "oversized":
        monkeypatch.setattr(storage_search, "MAX_SQL_CHARS", 60)
        plan.write_text(PLAN, encoding="utf-8")
        return
    if kind == "symlink":
        outside.write_text(PLAN, encoding="utf-8")
    plan.symlink_to(outside)


def _index_as_previous(monkeypatch, root: Path) -> None:
    previous = build_repository_file_manifest(root)
    monkeypatch.setattr(graph_sync, "_latest_indexed_manifest", AsyncMock(return_value=previous))


def _db() -> SimpleNamespace:
    result = SimpleNamespace(scalar_one_or_none=lambda: None)
    return SimpleNamespace(execute=AsyncMock(return_value=result), commit=AsyncMock())


async def _sync(monkeypatch, root: Path, *, enabled: bool = True) -> tuple[dict, dict | None]:
    # Return the sync plan and the cached result of a non-forced run on a ready repository.
    latest = root.parent / "latest.json"
    latest.write_text('{"files": []}', encoding="utf-8")
    monkeypatch.setattr(indexing_run, "_serialize_repository", lambda repo: {"id": repo.id})
    db, repo = _db(), SimpleNamespace(id="repo", last_index_status="ready")
    plan = await indexing_run._graph_sync_plan(
        db, repo=repo, repo_root=root, force=False, graph_sync_enabled=enabled
    )
    cached = await indexing_run._cached_index_result(
        db, repo=repo, force=False, latest_path=latest, graph_sync_enabled=enabled, sync_plan=plan
    )
    return plan, cached


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", OMITTED)
async def test_omitted_plan_added_after_indexing_is_rejected_instead_of_cached(
    monkeypatch, tmp_path: Path, kind
) -> None:
    root = tmp_path / "repo"
    _write(root, FILES)
    _index_as_previous(monkeypatch, root)
    _omit_plan(monkeypatch, root, kind)

    plan, cached = await _sync(monkeypatch, root)

    assert cached is None
    assert plan["added_paths"] == [SQL_PLAN_PATH]
    assert plan["modified_paths"] == plan["deleted_paths"] == []
    assert [item["path"] for item in plan["staleness_warnings"]] == [SQL_PLAN_PATH]
    snapshot = _build_snapshot(
        root,
        capabilities={},
        index_backend="ripgrep",
        semantic_backend="regex",
        structure_backend="regex",
        graph_backend="code_graph",
    )
    with pytest.raises(ValueError, match="not an authorized, readable resource"):
        build_native_code_graph_payload(repo_root=root, snapshot=snapshot)


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", OMITTED)
async def test_indexed_plan_that_becomes_omitted_is_modified(monkeypatch, tmp_path: Path, kind) -> None:
    root = tmp_path / "repo"
    _write(root, {**FILES, SQL_PLAN_PATH: PLAN})
    _index_as_previous(monkeypatch, root)
    _omit_plan(monkeypatch, root, kind)

    plan, cached = await _sync(monkeypatch, root)

    assert cached is None
    assert plan["modified_paths"] == [SQL_PLAN_PATH]
    assert plan["added_paths"] == plan["deleted_paths"] == []


@pytest.mark.parametrize("kind", OMITTED)
def test_omitted_plan_is_never_read(monkeypatch, tmp_path: Path, kind) -> None:
    root = tmp_path / "repo"
    _write(root, FILES)
    _omit_plan(monkeypatch, root, kind)
    read_bytes, read = Path.read_bytes, []

    def _record(path: Path) -> bytes:
        read.append(path.relative_to(root).as_posix())
        return read_bytes(path)

    monkeypatch.setattr(Path, "read_bytes", _record)
    manifest = build_repository_file_manifest(root)

    assert sorted(read) == sorted(FILES)
    assert set(manifest) == {*FILES, SQL_PLAN_PATH}


@pytest.mark.asyncio
@pytest.mark.parametrize("extra", [{}, {SQL_PLAN_PATH: PLAN}], ids=["no-plan", "readable-plan"])
async def test_unchanged_repository_stays_cached(monkeypatch, tmp_path: Path, extra) -> None:
    root = tmp_path / "repo"
    _write(root, {**FILES, **extra})
    _index_as_previous(monkeypatch, root)

    plan, cached = await _sync(monkeypatch, root)

    assert plan["has_changes"] is False
    assert cached is not None and cached["status"] == "cached"


@pytest.mark.asyncio
async def test_omitted_plan_below_the_root_is_ignored(monkeypatch, tmp_path: Path) -> None:
    root = tmp_path / "repo"
    _write(root, FILES)
    _index_as_previous(monkeypatch, root)
    (root / "db" / SQL_PLAN_PATH).symlink_to(tmp_path / "missing.json")

    plan, cached = await _sync(monkeypatch, root)

    assert plan["has_changes"] is False
    assert cached is not None


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", OMITTED)
async def test_disabled_graph_stays_cached(monkeypatch, tmp_path: Path, kind) -> None:
    root = tmp_path / "repo"
    _write(root, FILES)
    _omit_plan(monkeypatch, root, kind)

    plan, cached = await _sync(monkeypatch, root, enabled=False)

    assert plan == {}
    assert cached is not None and cached["status"] == "cached"


@pytest.mark.asyncio
async def test_changed_sql_pointer_changes_the_manifest(monkeypatch, tmp_path: Path) -> None:
    root, pointer = tmp_path / "repo", "db/current.sql"
    document = json.dumps({"version": 1, "databases": [{"baseline": ["db/base.sql"], "pointer": pointer}]})
    files = {**FILES, "db/other.sql": "SELECT 1;", pointer: "patch.sql", SQL_PLAN_PATH: document}
    _write(root, files)
    _index_as_previous(monkeypatch, root)
    before = build_repository_file_manifest(root)
    changed = {**files, pointer: "other.sql"}
    _write(root, {pointer: changed[pointer]})

    plan, cached = await _sync(monkeypatch, root)

    assert load_sql_plan(document, files).databases[0].migrations == ("db/patch.sql",)
    assert load_sql_plan(document, changed).databases[0].migrations == ("db/other.sql",)
    assert before[pointer]["file_hash"] != build_repository_file_manifest(root)[pointer]["file_hash"]
    assert cached is None
    assert plan["modified_paths"] == [pointer]
    assert plan["added_paths"] == plan["deleted_paths"] == []
