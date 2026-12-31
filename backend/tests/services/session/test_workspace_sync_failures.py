"""Workspace sync and restore report storage failures as results, keep local files and stay inside the workspace."""

from __future__ import annotations

import pytest

from app.models import Session
from app.services.session_workspace.workspace_restore import restore_session_workspace_from_storage
from app.services.session_workspace.workspace_storage import (
    SessionWorkspaceStorageConfig,
    WorkspaceStorageObject,
    get_workspace_storage_object,
    put_workspace_storage_object,
    workspace_current_object_key,
)
from app.services.session_workspace.workspace_sync import (
    capture_workspace_file_snapshot,
    sync_workspace_changes_since_snapshot,
    sync_workspace_file_after_write,
    sync_workspace_files_after_write,
    sync_workspace_full,
    sync_workspace_paths_after_delete,
)
from app.services.system_config import set_system_config_value
from app.services.system_config.constants import (
    AGENT_SESSION_WORKSPACE_STORAGE_BACKEND_KEY,
    AGENT_SESSION_WORKSPACE_STORAGE_BUCKET_KEY,
)

SECRET = "token-in-the-message"


@pytest.fixture
def config(tmp_path):
    return SessionWorkspaceStorageConfig(backend="filesystem", bucket=str(tmp_path / "objects"), prefix="p")


@pytest.fixture
def resolve(config):
    async def resolve_config(_db):
        return config

    return resolve_config


@pytest.fixture
def root(tmp_path):
    path = tmp_path / "workspace"
    path.mkdir()
    return path


@pytest.fixture
async def session(db):
    row = Session(id="sync-failure-session", user_id="user-1", metadata_={})
    db.add(row)
    await db.flush()
    return row


def _fail(*_args, **_kwargs):
    raise RuntimeError(SECRET)


async def _fail_to_resolve(_db):
    raise RuntimeError(SECRET)


@pytest.mark.asyncio
async def test_a_failed_file_mirror_is_reported_without_the_message_and_keeps_the_file(db, session, root, resolve):
    target = root / "a.txt"
    target.write_text("local", encoding="utf-8")

    result = await sync_workspace_file_after_write(
        db=db, session_id=session.id, workspace_root=root, file_path=target,
        put_object_func=_fail, resolve_config_func=resolve,
    )

    assert result == {"status": "error", "error": "workspace_file_sync_failed error_type=RuntimeError"}
    assert target.read_text(encoding="utf-8") == "local"


@pytest.mark.asyncio
async def test_a_file_outside_the_workspace_is_refused_also_through_a_symlink(db, session, root, tmp_path, resolve):
    outside = tmp_path / "outside.txt"
    outside.write_text("private", encoding="utf-8")
    link = root / "link.txt"
    link.symlink_to(outside)

    for path in (outside, root / ".." / "outside.txt", link):
        result = await sync_workspace_file_after_write(
            db=db, session_id=session.id, workspace_root=root, file_path=path,
            put_object_func=_fail, resolve_config_func=resolve,
        )
        assert result == {"status": "error", "error": "file_path_outside_workspace"}


@pytest.mark.asyncio
async def test_one_failed_file_makes_the_batch_an_error_and_the_others_are_still_mirrored(
    db, session, root, tmp_path, config, resolve
):
    (root / "a.txt").write_text("a", encoding="utf-8")
    outside = tmp_path / "outside.txt"
    outside.write_text("private", encoding="utf-8")

    result = await sync_workspace_files_after_write(
        db=db, session_id=session.id, workspace_root=root, file_paths=[outside, root / "a.txt", root / "missing.txt"],
        resolve_config_func=resolve,
    )

    assert result == {
        "status": "error", "synced": 1, "skipped": 1,
        "errors": [{"status": "error", "error": "file_path_outside_workspace"}],
    }
    key = workspace_current_object_key(config, session_id=session.id, relative_path="a.txt")
    assert get_workspace_storage_object(config, object_key=key) == b"a"


@pytest.mark.asyncio
async def test_a_failed_delete_mirror_is_reported(db, resolve):
    failed = {"status": "error", "error": "workspace_delete_sync_failed error_type=RuntimeError"}
    assert await sync_workspace_paths_after_delete(
        db=db, session_id="s", relative_paths=["a.txt"], delete_object_func=_fail, resolve_config_func=resolve
    ) == failed
    escaped = await sync_workspace_paths_after_delete(
        db=db, session_id="s", relative_paths=["../other/a.txt"], resolve_config_func=resolve
    )
    assert escaped == {"status": "error", "error": "workspace_delete_sync_failed error_type=ValueError"}


@pytest.mark.asyncio
async def test_changes_since_a_snapshot_mirror_writes_and_deletes(db, session, root, config):
    await set_system_config_value(db, key=AGENT_SESSION_WORKSPACE_STORAGE_BACKEND_KEY, value="filesystem")
    await set_system_config_value(db, key=AGENT_SESSION_WORKSPACE_STORAGE_BUCKET_KEY, value=config.bucket)
    (root / "gone.txt").write_text("gone", encoding="utf-8")
    before = capture_workspace_file_snapshot(root)
    (root / "gone.txt").unlink()
    (root / "new.txt").write_text("new", encoding="utf-8")

    result = await sync_workspace_changes_since_snapshot(
        db=db, session_id=session.id, workspace_root=root, before_snapshot=before
    )

    assert (result["status"], result["changed"], result["deleted"]) == ("synced", 1, 1)
    assert result["write"]["files"][0]["relative_path"] == "new.txt"
    assert result["delete"]["keys"] == [f"sessions/{session.id}/workspace/current/gone.txt"]


@pytest.mark.asyncio
async def test_a_full_sync_reports_config_manifest_and_file_failures(db, session, root, config, resolve, tmp_path):
    (root / "a.txt").write_text("a", encoding="utf-8")
    failed = {"status": "error", "error": "workspace_full_sync_failed error_type=RuntimeError"}

    assert await sync_workspace_full(
        db=db, session_id=session.id, workspace_root=root, resolve_config_func=_fail_to_resolve
    ) == failed
    assert await sync_workspace_full(
        db=db, session_id=session.id, workspace_root=root, put_manifest_func=_fail, resolve_config_func=resolve
    ) == failed

    (root / "b.txt").write_text("b", encoding="utf-8")
    key = workspace_current_object_key(config, session_id=session.id, relative_path="b.txt")
    (tmp_path / "objects" / key).mkdir()
    result = await sync_workspace_full(
        db=db, session_id=session.id, workspace_root=root, put_manifest_func=_fail, resolve_config_func=resolve
    )
    assert result["status"] == "error"
    assert (result["write"]["status"], result["write"]["synced"]) == ("error", 1)
    assert result["write"]["errors"] == [
        {"status": "error", "error": "workspace_file_sync_failed error_type=IsADirectoryError"}
    ]


@pytest.mark.asyncio
async def test_a_restore_never_writes_outside_the_workspace(db, session, root, config, resolve):
    prefix = f"p/sessions/{session.id}/workspace/current"

    def listed(_config, *, object_prefix):
        assert object_prefix == prefix
        return [WorkspaceStorageObject(key=f"{prefix}/../../escaped.txt", size_bytes=1)]

    result = await restore_session_workspace_from_storage(
        db=db, session=session, workspace_root=root, resolve_config_func=resolve,
        list_objects_func=listed, get_object_func=_fail,
    )

    assert result == {"status": "error", "error": "workspace_restore_failed error_type=ValueError"}
    assert list(root.iterdir()) == []
    assert "workspace_storage" not in session.metadata_


@pytest.mark.asyncio
async def test_a_restore_ignores_foreign_keys_and_keeps_the_recorded_storage(db, session, root, config, resolve):
    recorded = {"backend": "s3", "bucket": "first", "prefix": "", "object_scope": "sessions"}
    session.metadata_ = {"workspace_storage": recorded}
    key = workspace_current_object_key(config, session_id=session.id, relative_path="src/a.txt")
    put_workspace_storage_object(config, object_key=key, payload=b"a")

    def listed(_config, *, object_prefix):
        return [
            WorkspaceStorageObject(key=f"{object_prefix}-other/b.txt", size_bytes=1),
            WorkspaceStorageObject(key=key, size_bytes=1),
        ]

    result = await restore_session_workspace_from_storage(
        db=db, session=session, workspace_root=root, resolve_config_func=resolve, list_objects_func=listed
    )

    assert (result["status"], result["files"]) == ("restored", ["src/a.txt"])
    assert (root / "src" / "a.txt").read_bytes() == b"a"
    assert session.metadata_["workspace_storage"] == recorded


@pytest.mark.asyncio
async def test_a_failed_download_is_reported_without_the_message(db, session, root, config, resolve):
    key = workspace_current_object_key(config, session_id=session.id, relative_path="a.txt")
    put_workspace_storage_object(config, object_key=key, payload=b"a")

    result = await restore_session_workspace_from_storage(
        db=db, session=session, workspace_root=root, resolve_config_func=resolve, get_object_func=_fail
    )

    assert result == {"status": "error", "error": "workspace_restore_failed error_type=RuntimeError"}
