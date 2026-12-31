from __future__ import annotations

import os
import time
import uuid

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models import Session
from app.services.session_workspace import workspace, workspace_files

pytestmark = pytest.mark.asyncio


@pytest.fixture
def base(tmp_path, monkeypatch):
    root = (tmp_path / "sessions").resolve()
    root.mkdir()

    async def base_dir(_db):
        return root

    monkeypatch.setattr(workspace, "get_session_workspace_base_dir", base_dir)
    return root


@pytest.fixture
def synced(monkeypatch):
    calls: list[tuple[str, list[str]]] = []

    async def written(*, workspace_root, file_paths, **_ids):
        calls.append(("write", [path.relative_to(workspace_root).as_posix() for path in file_paths]))
        return {"status": "synced"}

    async def deleted(*, relative_paths, **_ids):
        calls.append(("delete", relative_paths))
        return {"status": "error", "error": "synthetic outage"}

    monkeypatch.setattr(workspace_files, "sync_workspace_files_after_write", written)
    monkeypatch.setattr(workspace_files, "sync_workspace_paths_after_delete", deleted)
    return calls


async def _session(db, *, status: str = "active") -> str:
    session = Session(id=str(uuid.uuid4()), user_id="user-1", status=status, metadata_={})
    db.add(session)
    await db.flush()
    return session.id


async def _files(db, session_id, *names):
    root = await workspace.get_session_workspace_root(db, session_id)
    for name in names:
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(name, encoding="utf-8")
    return root


async def test_rename_moves_the_files_and_mirrors_old_and_new_paths(db, base, synced, caplog):
    session_id = await _session(db)
    root = await _files(db, session_id, "docs/a.txt", "docs/b.txt")

    target = await workspace.rename_workspace_path(db, session_id, "docs", "my guides")

    assert target == root / "my-guides"
    assert synced == [("write", ["my-guides/a.txt", "my-guides/b.txt"]), ("delete", ["docs/a.txt", "docs/b.txt"])]
    assert "Session workspace rename delete sync failed: synthetic outage" in caplog.text


async def test_rename_refuses_missing_existing_and_outside_paths(db, base, synced):
    session_id = await _session(db)
    root = await _files(db, session_id, "a.txt", "b.txt")

    with pytest.raises(FileNotFoundError):
        await workspace.rename_workspace_path(db, session_id, "missing.txt", "c.txt")
    with pytest.raises(FileExistsError):
        await workspace.rename_workspace_path(db, session_id, "a.txt", "b.txt")
    with pytest.raises(ValueError, match="inside the session workspace"):
        await workspace.rename_workspace_path(db, session_id, "../x", "c.txt")
    with pytest.raises(ValueError, match="Target must stay inside the workspace"):
        await workspace.rename_workspace_path(db, session_id, "", "elsewhere")
    assert {item.name for item in root.iterdir()} == {"a.txt", "b.txt"}
    assert synced == []


async def test_move_skips_missing_sources_and_refuses_an_occupied_target(db, base, synced):
    session_id = await _session(db)
    root = await _files(db, session_id, "a.txt", "b.txt", "out/b.txt")

    assert await workspace.move_workspace_paths(db, session_id, ["missing", "a.txt"], "out") == [root / "out/a.txt"]
    with pytest.raises(FileExistsError):
        await workspace.move_workspace_paths(db, session_id, ["b.txt"], "out")
    assert (root / "b.txt").exists()
    assert synced == [("write", ["out/a.txt"]), ("delete", ["a.txt"])]


async def test_delete_keeps_the_root_and_removes_nested_targets_first(db, base, synced):
    session_id = await _session(db)
    root = await _files(db, session_id, "docs/a.txt", "docs/b.txt")

    assert await workspace.delete_workspace_paths(db, session_id, ["", "docs", "docs/a.txt", "missing"]) == 2
    assert root.is_dir()
    assert list(root.iterdir()) == []
    assert synced == [("delete", ["docs/a.txt"]), ("delete", ["docs/b.txt"])]


async def test_clean_empties_the_workspace_and_reports_the_count(db, base, synced):
    session_id = await _session(db)
    root = await _files(db, session_id, "a.txt", "docs/b.txt")

    assert await workspace.clean_session_workspace(db, session_id) == {"rootPath": str(root), "removed": 2}
    assert list(root.iterdir()) == []


async def test_cleanup_removes_expired_workspaces_but_keeps_busy_and_fresh_ones(db, base, monkeypatch):
    async def one_hour(_db):
        return 1

    monkeypatch.setattr(workspace, "get_session_workspace_max_age_hours", one_hour)
    busy = await _session(db, status="running")
    for name in (busy, "expired", "fresh"):
        (base / name).mkdir()
    two_hours_ago = time.time() - 7200
    for name in (busy, "expired"):
        os.utime(base / name, (two_hours_ago, two_hours_ago))

    result = await workspace.cleanup_expired_session_workspaces(db)

    assert result == {"baseDir": str(base), "maxAgeHours": 1, "deleted": ["expired"], "skipped": [busy]}
    assert {item.name for item in base.iterdir()} == {busy, "fresh"}


async def test_the_worker_records_a_failed_round_and_raises(db, monkeypatch):
    recorded: list[str] = []

    async def failing(_db):
        raise RuntimeError("synthetic outage")

    async def record(_factory, *, worker_name, error, **_facts):
        recorded.append(f"{worker_name}: {error}")

    monkeypatch.setattr(workspace, "cleanup_expired_session_workspaces", failing)
    monkeypatch.setattr(workspace, "record_background_worker_failure", record)
    worker = workspace.SessionWorkspaceCleanupWorker(async_sessionmaker(db.bind, class_=AsyncSession))

    with pytest.raises(RuntimeError, match="synthetic outage"):
        await worker.run_once()
    assert recorded == ["session_workspace_cleanup_worker: synthetic outage"]
