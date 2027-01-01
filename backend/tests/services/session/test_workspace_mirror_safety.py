"""The mirror only loses objects whose local files are really gone, and the manifest lists no symlinks."""

from __future__ import annotations

import shutil

import pytest

from app.models import Session
from app.services.session_workspace import workspace_sync
from app.services.session_workspace.workspace_storage import (
    SessionWorkspaceStorageConfig,
    get_workspace_manifest,
    put_workspace_storage_object,
    workspace_current_object_key,
)
from app.services.session_workspace.workspace_sync import (
    WorkspaceSyncPolicy,
    capture_workspace_file_snapshot,
    sync_workspace_changes_since_snapshot,
    sync_workspace_full,
    sync_workspace_paths_after_delete,
)
from app.services.system_config import set_system_config_value
from app.services.system_config.constants import (
    AGENT_SESSION_WORKSPACE_STORAGE_BACKEND_KEY,
    AGENT_SESSION_WORKSPACE_STORAGE_BUCKET_KEY,
)

SESSION_ID = "mirror-safety-session"
NO_CHANGES = {"status": "skipped", "reason": "no_changes"}


class Mirror:
    def __init__(self, db, root, config):
        self.db, self.root, self.config = db, root, config

    def _key(self, relative_path):
        return workspace_current_object_key(self.config, session_id=SESSION_ID, relative_path=relative_path)

    def add(self, *relative_paths):
        for relative_path in relative_paths:
            target = self.root / relative_path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("content", encoding="utf-8")
            put_workspace_storage_object(self.config, object_key=self._key(relative_path), payload=b"mirrored")

    def has(self, relative_path):
        return (self.root.parent / "objects" / self._key(relative_path)).is_file()

    async def sync(self, before, policy=None, root=None):
        return await sync_workspace_changes_since_snapshot(
            db=self.db, session_id=SESSION_ID, workspace_root=root or self.root, before_snapshot=before,
            policy=policy or WorkspaceSyncPolicy(),
        )


@pytest.fixture
async def mirror(db, tmp_path):
    config = SessionWorkspaceStorageConfig(backend="filesystem", bucket=str(tmp_path / "objects"))
    await set_system_config_value(db, key=AGENT_SESSION_WORKSPACE_STORAGE_BACKEND_KEY, value=config.backend)
    await set_system_config_value(db, key=AGENT_SESSION_WORKSPACE_STORAGE_BUCKET_KEY, value=config.bucket)
    db.add(Session(id=SESSION_ID, user_id="user-1", metadata_={}))
    await db.flush()
    root = tmp_path / "workspace"
    root.mkdir()
    return Mirror(db, root, config)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "policy",
    [
        WorkspaceSyncPolicy(excluded_dirs=frozenset({"src"})),
        WorkspaceSyncPolicy(excluded_globs=frozenset({"*.txt"})),
        WorkspaceSyncPolicy(max_file_size_bytes=3),
    ],
    ids=["excluded_dir", "excluded_glob", "size_limit"],
)
async def test_a_filtered_file_that_still_exists_stays_mirrored(mirror, policy):
    mirror.add("src/kept.txt", "src/gone.txt")
    before = capture_workspace_file_snapshot(mirror.root)
    (mirror.root / "src/gone.txt").unlink()

    result = await mirror.sync(before, policy)

    assert (result["status"], result["deleted"]) == ("synced", 1)
    assert (mirror.has("src/kept.txt"), mirror.has("src/gone.txt")) == (True, False)


@pytest.mark.asyncio
async def test_a_file_that_grows_over_the_size_limit_stays_mirrored(mirror):
    policy = WorkspaceSyncPolicy(max_file_size_bytes=10)
    mirror.add("a.txt")
    before = capture_workspace_file_snapshot(mirror.root, policy=policy)
    (mirror.root / "a.txt").write_text("more than ten bytes", encoding="utf-8")

    assert await mirror.sync(before, policy) == NO_CHANGES
    assert mirror.has("a.txt")


@pytest.mark.asyncio
async def test_a_file_pushed_out_by_the_count_limit_stays_mirrored(mirror):
    policy = WorkspaceSyncPolicy(max_file_count=2)
    mirror.add("b.txt", "c.txt")
    before = capture_workspace_file_snapshot(mirror.root, policy=policy)
    (mirror.root / "a.txt").write_text("new", encoding="utf-8")

    result = await mirror.sync(before, policy)

    assert (result["changed"], result["deleted"]) == (1, 0)
    assert all(mirror.has(path) for path in ("a.txt", "b.txt", "c.txt"))


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", [0o000, 0o400], ids=["closed", "list_only"])
async def test_files_in_an_unreadable_directory_stay_mirrored(mirror, mode):
    mirror.add("closed/a.txt", "gone.txt")
    before = capture_workspace_file_snapshot(mirror.root)
    (mirror.root / "gone.txt").unlink()
    (mirror.root / "closed").chmod(mode)
    try:
        result = await mirror.sync(before)
    finally:
        (mirror.root / "closed").chmod(0o700)

    assert (result["status"], result["deleted"]) == ("synced", 1)
    assert (mirror.has("closed/a.txt"), mirror.has("gone.txt")) == (True, False)


@pytest.mark.asyncio
async def test_deleted_moved_and_replaced_files_leave_the_mirror(mirror):
    mirror.add("tree/deep/a.txt", "old.txt", "becomes_dir")
    before = capture_workspace_file_snapshot(mirror.root)
    shutil.rmtree(mirror.root / "tree")
    (mirror.root / "old.txt").rename(mirror.root / "new.txt")
    (mirror.root / "becomes_dir").unlink()
    (mirror.root / "becomes_dir").mkdir()

    result = await mirror.sync(before)

    assert (result["status"], result["changed"], result["deleted"]) == ("synced", 1, 3)
    assert not any(mirror.has(path) for path in ("tree/deep/a.txt", "old.txt", "becomes_dir"))
    assert mirror.has("new.txt")


@pytest.mark.asyncio
async def test_a_missing_or_unreachable_root_deletes_nothing(mirror, tmp_path):
    mirror.add("a.txt")
    before = capture_workspace_file_snapshot(mirror.root)
    closed = tmp_path / "closed"
    closed.mkdir()
    mirror.root.rename(closed / "workspace")
    unavailable = {"status": "skipped", "reason": "workspace_root_unavailable"}

    assert await mirror.sync(before) == unavailable
    mirror.root.write_text("a file, not a directory", encoding="utf-8")
    assert await mirror.sync(before) == unavailable

    closed.chmod(0o000)
    try:
        result = await mirror.sync(before, root=closed / "workspace")
    finally:
        closed.chmod(0o700)
    assert result["status"] == "skipped"
    assert mirror.has("a.txt")


@pytest.mark.asyncio
async def test_a_root_that_disappears_during_the_sync_deletes_nothing(mirror, monkeypatch):
    mirror.add("a.txt")
    before = capture_workspace_file_snapshot(mirror.root)

    def root_disappears(root, *, policy):
        shutil.rmtree(root)
        return {}

    monkeypatch.setattr(workspace_sync, "capture_workspace_file_snapshot", root_disappears)

    assert await mirror.sync(before) == NO_CHANGES
    assert mirror.has("a.txt")


@pytest.mark.asyncio
async def test_a_path_behind_an_outside_symlink_deletes_nothing(mirror, tmp_path):
    mirror.add("linked/a.txt")
    before = capture_workspace_file_snapshot(mirror.root)
    shutil.rmtree(mirror.root / "linked")
    (tmp_path / "outside").mkdir()
    (mirror.root / "linked").symlink_to(tmp_path / "outside")

    assert await mirror.sync(before) == NO_CHANGES
    assert mirror.has("linked/a.txt")


@pytest.mark.asyncio
async def test_traversal_paths_in_the_snapshot_are_ignored_and_real_deletes_still_happen(mirror):
    mirror.add("gone.txt")
    (mirror.root / "gone.txt").unlink()
    before = dict.fromkeys(["gone.txt", "../a.txt", "x/../../a.txt", "..\\a.txt", "/a.txt", ""], (1, 1))

    result = await mirror.sync(before)

    assert (result["status"], result["deleted"]) == ("synced", 1)
    assert not mirror.has("gone.txt")


@pytest.mark.asyncio
async def test_a_vanished_name_keeps_the_object_it_shares_with_an_existing_file(mirror):
    mirror.add("dir/a.txt")
    before = {**capture_workspace_file_snapshot(mirror.root), "dir\\a.txt": (1, 1)}  # both map to one object key

    assert await mirror.sync(before) == NO_CHANGES
    assert mirror.has("dir/a.txt")


@pytest.mark.asyncio
async def test_one_traversal_path_refuses_the_whole_delete_batch(mirror):
    mirror.add("a.txt")

    result = await sync_workspace_paths_after_delete(
        db=mirror.db, session_id=SESSION_ID, relative_paths=["a.txt", "b/../../x"]
    )

    assert result == {"status": "error", "error": "workspace_delete_sync_failed error_type=ValueError"}
    assert mirror.has("a.txt")


@pytest.mark.asyncio
async def test_the_manifest_lists_no_symlink_that_leaves_the_root(mirror, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "private.txt").write_text("private", encoding="utf-8")
    mirror.add("a.txt")
    (mirror.root / "file_link.txt").symlink_to(outside / "private.txt")
    (mirror.root / "dir_link").symlink_to(outside)
    (mirror.root / "broken.txt").symlink_to(outside / "missing.txt")
    (mirror.root / "loop.txt").symlink_to(mirror.root / "loop.txt")

    result = await sync_workspace_full(db=mirror.db, session_id=SESSION_ID, workspace_root=mirror.root)

    manifest = get_workspace_manifest(mirror.config, session_id=SESSION_ID)
    assert (result["status"], result["file_count"], manifest["file_count"]) == ("synced", 1, 1)
    assert [item["path"] for item in manifest["files"]] == ["a.txt"]
    assert not mirror.has("file_link.txt")


@pytest.mark.asyncio
async def test_symlinks_inside_the_root_add_no_upload_manifest_entry_or_excluded_file(mirror):
    mirror.add("src/a.txt", ".git/config")
    (mirror.root / "a_link.txt").symlink_to("src/a.txt")
    (mirror.root / "chain.txt").symlink_to("a_link.txt")
    (mirror.root / "config_link").symlink_to(".git/config")
    (mirror.root / "dir_link").symlink_to("src")

    result = await sync_workspace_full(db=mirror.db, session_id=SESSION_ID, workspace_root=mirror.root)

    files = get_workspace_manifest(mirror.config, session_id=SESSION_ID)["files"]
    assert [item["path"] for item in files] == ["src/a.txt"]
    assert [item["key"] for item in result["write"]["files"]] == [item["object_key"] for item in files]


@pytest.mark.asyncio
async def test_symlinks_do_not_use_up_the_file_count_limit(mirror):
    mirror.add("b.txt", "c.txt", "d.txt")
    (mirror.root / "a_link.txt").symlink_to("d.txt")

    snapshot = capture_workspace_file_snapshot(mirror.root, policy=WorkspaceSyncPolicy(max_file_count=2))

    assert list(snapshot) == ["b.txt", "c.txt"]


@pytest.mark.asyncio
async def test_a_file_replaced_by_an_outside_symlink_keeps_its_object(mirror, tmp_path):
    mirror.add("a.txt")
    before = capture_workspace_file_snapshot(mirror.root)
    (tmp_path / "private.txt").write_text("private", encoding="utf-8")
    (mirror.root / "a.txt").unlink()
    (mirror.root / "a.txt").symlink_to(tmp_path / "private.txt")

    assert await mirror.sync(before) == NO_CHANGES
    assert mirror.has("a.txt")
