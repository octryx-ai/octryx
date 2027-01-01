"""A workspace directory that cannot be replaced is filled in place without touching foreign content, and a workspace
with damaged session metadata can still be deleted."""

from __future__ import annotations

import errno
import os
import shutil
import stat
import tempfile
from pathlib import Path

import pytest

from app.models import Session
from app.services.session_workspace import workspace
from app.services.session_workspace.workspace_restore import restore_session_workspace_from_storage
from app.services.session_workspace.workspace_storage import SessionWorkspaceStorageConfig, WorkspaceStorageObject

CONFIG = SessionWorkspaceStorageConfig(backend="s3", bucket="bucket", prefix="p")
FILES = {"a.txt": b"a", "src/b.txt": b"b", "src/deep/c.txt": b"c"}
LOCAL_CONTENT = {"status": "skipped", "reason": "local_workspace_not_empty"}
NOT_REPLACEABLE = [errno.EBUSY, errno.EXDEV, errno.EACCES, errno.EPERM, errno.EROFS]


class FakeDb:
    async def flush(self):
        return None


@pytest.fixture
def temp_dir(tmp_path, monkeypatch):
    path = tmp_path / "system-temp"
    path.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(path))
    return path


@pytest.fixture
def root(tmp_path):
    path = tmp_path / "base" / "workspace"
    path.mkdir(parents=True)
    return path


@pytest.fixture
def restore(root, temp_dir):
    session = Session(id="edge-session", user_id="user-1", metadata_={})

    async def resolve(_db):
        return CONFIG

    def listed(_config, *, object_prefix):
        return [WorkspaceStorageObject(key=f"{object_prefix}/{path}", size_bytes=1) for path in FILES]

    def fetch(_config, *, object_key):
        return FILES[object_key.partition("/workspace/current/")[2]]

    async def run(get_object_func=fetch):
        return await restore_session_workspace_from_storage(
            db=FakeDb(), session=session, workspace_root=root, resolve_config_func=resolve,
            list_objects_func=listed, get_object_func=get_object_func,
        )

    return run


@pytest.fixture
def refuse_rename(monkeypatch):
    def refuse(code):
        def rename(_self, _target):
            raise OSError(code, os.strerror(code))

        monkeypatch.setattr(Path, "rename", rename)

    return refuse


@pytest.fixture
def before_copy(monkeypatch):
    copy = shutil.copyfileobj

    def install(action):
        def copy_after_action(source, target):
            action(Path(source.name).name, target)
            copy(source, target)

        monkeypatch.setattr(shutil, "copyfileobj", copy_after_action)

    return install


def _files(root):
    return {path.relative_to(root).as_posix(): path.read_bytes() for path in root.rglob("*") if path.is_file()}


def _assert_no_staging(root, temp_dir):
    assert list(root.parent.iterdir()) == [root]
    assert list(temp_dir.iterdir()) == []


@pytest.mark.parametrize("code", NOT_REPLACEABLE)
async def test_a_root_that_cannot_be_replaced_is_filled_in_place(restore, refuse_rename, root, temp_dir, code):
    refuse_rename(code)
    root.chmod(0o750)
    inode = root.stat().st_ino

    result = await restore()

    assert (result["status"], result["files"]) == ("restored", list(FILES))
    assert _files(root) == FILES
    assert (root.stat().st_ino, stat.S_IMODE(root.stat().st_mode)) == (inode, 0o750)
    _assert_no_staging(root, temp_dir)
    assert await restore() == LOCAL_CONTENT


@pytest.mark.skipif(os.geteuid() == 0, reason="root ignores directory permissions")
async def test_a_writable_root_below_a_read_only_directory_is_restored(restore, root, temp_dir, monkeypatch):
    monkeypatch.setattr(Path, "rename", lambda *_: pytest.fail("must keep system temp staging private"))
    root.parent.chmod(0o555)
    try:
        assert (await restore())["status"] == "restored"
    finally:
        root.parent.chmod(0o755)
    assert _files(root) == FILES
    _assert_no_staging(root, temp_dir)


async def test_a_replaceable_root_is_still_replaced_in_one_step(restore, before_copy, root):
    before_copy(lambda *_args: pytest.fail("the workspace was filled in place"))
    inode = root.stat().st_ino

    assert (await restore())["status"] == "restored"
    assert root.stat().st_ino != inode


async def test_another_rename_error_is_reported_without_a_fallback(restore, refuse_rename, root, temp_dir):
    refuse_rename(errno.EIO)

    assert await restore() == {"status": "error", "error": "workspace_restore_failed error_type=OSError"}
    assert list(root.iterdir()) == []
    _assert_no_staging(root, temp_dir)


async def test_a_failed_download_can_be_repeated_without_replacing_the_root(restore, refuse_rename, root, temp_dir):
    refuse_rename(errno.EBUSY)

    def fail_midway(_config, *, object_key):
        if object_key.endswith("b.txt"):
            raise ConnectionError("connection lost")
        return b"incomplete"

    result = await restore(fail_midway)
    assert result == {"status": "error", "error": "workspace_restore_failed error_type=ConnectionError"}
    assert list(root.iterdir()) == []
    _assert_no_staging(root, temp_dir)

    assert (await restore())["status"] == "restored"
    assert _files(root) == FILES


async def test_a_full_disk_while_filling_takes_everything_back_and_can_be_repeated(
    restore, refuse_rename, before_copy, root, temp_dir
):
    refuse_rename(errno.EBUSY)
    disk = {"full": True}

    def write_partly(name, target):
        if disk["full"] and name == "c.txt":
            target.write(b"partial")
            raise OSError(errno.ENOSPC, "no space left")

    before_copy(write_partly)
    assert await restore() == {"status": "error", "error": "workspace_restore_failed error_type=OSError"}
    assert list(root.iterdir()) == []
    _assert_no_staging(root, temp_dir)

    disk["full"] = False
    assert (await restore())["status"] == "restored"
    assert _files(root) == FILES


async def test_content_that_arrives_before_filling_is_kept(restore, monkeypatch, root, temp_dir):
    def rename(_self, _target):
        (root / "foreign.txt").write_bytes(b"foreign")
        raise OSError(errno.EBUSY, "busy")

    monkeypatch.setattr(Path, "rename", rename)

    assert await restore() == LOCAL_CONTENT
    assert _files(root) == {"foreign.txt": b"foreign"}
    _assert_no_staging(root, temp_dir)


async def test_a_conflicting_foreign_file_is_never_overwritten_or_removed(restore, refuse_rename, before_copy, root):
    refuse_rename(errno.EBUSY)

    def write_foreign(name, _target):
        if name == "b.txt":
            (root / "a.txt").write_bytes(b"changed by somebody else")
            (root / "src" / "deep").mkdir()
            (root / "src" / "deep" / "own.txt").write_bytes(b"foreign")

    before_copy(write_foreign)

    assert await restore() == LOCAL_CONTENT
    assert _files(root) == {"a.txt": b"changed by somebody else", "src/deep/own.txt": b"foreign"}


async def test_a_directory_swapped_for_a_symlink_is_not_followed(restore, refuse_rename, before_copy, root, tmp_path):
    refuse_rename(errno.EBUSY)
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "b.txt").write_bytes(b"private")

    def swap(name, _target):
        if name == "b.txt":
            (root / "src").replace(tmp_path / "moved")
            (root / "src").symlink_to(outside)

    before_copy(swap)

    assert (await restore())["status"] == "error"
    assert [path.name for path in outside.iterdir()] == ["b.txt"]
    assert (outside / "b.txt").read_bytes() == b"private"
    assert (root / "src").is_symlink()


async def test_an_interrupt_while_filling_takes_everything_back(restore, refuse_rename, before_copy, root, temp_dir):
    class Interrupted(BaseException):
        pass

    def interrupt(name, _target):
        if name == "b.txt":
            raise Interrupted

    refuse_rename(errno.EBUSY)
    before_copy(interrupt)
    with pytest.raises(Interrupted):
        await restore()
    assert list(root.iterdir()) == []
    _assert_no_staging(root, temp_dir)


@pytest.fixture
def base_dir(tmp_path, monkeypatch):
    path = tmp_path / "workspaces"
    path.mkdir()
    monkeypatch.setenv(workspace.SESSION_WORKSPACE_BASE_DIR_ENV, str(path))
    return path


async def _add_session(db, metadata):
    row = Session(id="damaged-session", user_id="user-1", metadata_=metadata)
    db.add(row)
    await db.flush()
    return row


@pytest.mark.parametrize("damaged", [["legacy"], "/somewhere/else", 7])
async def test_deleting_with_damaged_metadata_removes_only_the_default_directory(db, base_dir, damaged):
    row = await _add_session(db, damaged)
    (base_dir / row.id).mkdir()
    (base_dir / row.id / "a.txt").write_bytes(b"a")
    (base_dir / "other-session").mkdir()

    assert await workspace.delete_session_workspace(db, row.id) is True
    assert list(base_dir.iterdir()) == [base_dir / "other-session"]
    assert row.metadata_ == damaged
    assert await workspace.delete_session_workspace(db, row.id) is False


@pytest.mark.parametrize("metadata", [{}, {"title": "kept"}, None, ["legacy"]])
async def test_looking_up_a_root_without_creating_it_changes_nothing(db, base_dir, metadata):
    row = await _add_session(db, metadata)

    assert await workspace.get_session_workspace_root(db, row.id, create=False) == (base_dir / row.id).resolve()
    assert row.metadata_ == metadata
    assert list(base_dir.iterdir()) == []


async def test_creating_a_root_still_refuses_damaged_metadata(db, base_dir):
    row = await _add_session(db, ["legacy"])

    with pytest.raises(TypeError, match="metadata"):
        await workspace.get_session_workspace_root(db, row.id)
    assert row.metadata_ == ["legacy"]
    assert list(base_dir.iterdir()) == []


async def test_deleting_does_not_hide_other_type_errors(db, monkeypatch):
    row = await _add_session(db, {})

    async def fail(_db, _session_id):
        raise TypeError("unrelated")

    monkeypatch.setattr(workspace, "default_session_workspace_root", fail)
    with pytest.raises(TypeError, match="unrelated"):
        await workspace.delete_session_workspace(db, row.id)
