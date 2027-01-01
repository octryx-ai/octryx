"""A failed restore leaves the workspace empty and can be repeated, local content and invalid metadata survive, and an
S3 listing follows every page."""

from __future__ import annotations

import io
import stat
from functools import partial

import pytest

from app.models import Session
from app.services.session_workspace.workspace_restore import restore_session_workspace_from_storage
from app.services.session_workspace.workspace_storage import (
    SessionWorkspaceStorageConfig,
    get_workspace_storage_object,
    list_workspace_storage_objects,
)

CONFIG = SessionWorkspaceStorageConfig(backend="s3", bucket="bucket", prefix="p")
CURRENT = "p/sessions/retry-session/workspace/current"
FILES = {"a.txt": b"a", "src/b.txt": b"b", "src/c.txt": b"c"}
LOCAL_CONTENT = {"status": "skipped", "reason": "local_workspace_not_empty"}


class PagedS3Client:
    def __init__(self, files: dict[str, bytes], *, page_size: int = 1000):
        self.objects = {f"{CURRENT}/{path}": payload for path, payload in files.items()}
        self.page_size = page_size
        self.failing_key: str | None = None
        self.list_calls: list[dict] = []

    def list_objects_v2(self, **kwargs):
        self.list_calls.append(kwargs)
        keys = sorted(key for key in self.objects if key.startswith(kwargs["Prefix"]))
        start = int(kwargs.get("ContinuationToken", "0"))
        end = start + self.page_size
        page = {"Contents": [{"Key": key, "Size": len(self.objects[key])} for key in keys[start:end]]}
        if end < len(keys):
            page |= {"IsTruncated": True, "NextContinuationToken": str(end)}
        return page

    def get_object(self, **kwargs):
        if kwargs["Key"] == self.failing_key:
            raise ConnectionError("connection lost")
        return {"Body": io.BytesIO(self.objects[kwargs["Key"]])}


class FakeDb:
    def __init__(self):
        self.flush_error: Exception | None = None

    async def flush(self):
        if self.flush_error:
            raise self.flush_error


@pytest.fixture
def client():
    return PagedS3Client(FILES)


@pytest.fixture
def fake_db():
    return FakeDb()


@pytest.fixture
def session():
    return Session(id="retry-session", user_id="user-1", metadata_={})


@pytest.fixture
def root(tmp_path):
    path = tmp_path / "base" / "workspace"
    path.mkdir(parents=True)
    return path


@pytest.fixture
def restore(fake_db, session, root, client):
    async def resolve(_db):
        return CONFIG

    async def run(**overrides):
        arguments = {
            "list_objects_func": partial(list_workspace_storage_objects, s3_client_factory=lambda: client),
            "get_object_func": partial(get_workspace_storage_object, s3_client_factory=lambda: client),
        }
        return await restore_session_workspace_from_storage(
            db=fake_db, session=session, workspace_root=root, resolve_config_func=resolve, **(arguments | overrides)
        )

    return run


def _files(root):
    return {path.relative_to(root).as_posix(): path.read_bytes() for path in root.rglob("*") if path.is_file()}


def _assert_untouched(root):
    assert list(root.iterdir()) == []
    assert list(root.parent.iterdir()) == [root]  # no staging directory is left behind


@pytest.mark.asyncio
async def test_a_download_failure_midway_leaves_the_workspace_empty_and_the_retry_restores_everything(
    restore, client, session, root
):
    client.failing_key = f"{CURRENT}/src/b.txt"
    assert await restore() == {"status": "error", "error": "workspace_restore_failed error_type=ConnectionError"}
    _assert_untouched(root)
    assert session.metadata_ == {}

    client.failing_key = None
    result = await restore()

    assert (result["status"], result["file_count"], result["files"]) == ("restored", 3, sorted(FILES))
    assert _files(root) == FILES
    assert list(root.parent.iterdir()) == [root]
    assert session.metadata_["workspace_storage"] == CONFIG.to_metadata()
    assert await restore() == LOCAL_CONTENT


@pytest.mark.asyncio
async def test_a_failed_metadata_write_can_be_repeated_as_well(restore, fake_db, root):
    fake_db.flush_error = RuntimeError("database gone")
    assert await restore() == {"status": "error", "error": "workspace_restore_failed error_type=RuntimeError"}
    _assert_untouched(root)

    fake_db.flush_error = None
    assert (await restore())["status"] == "restored"
    assert _files(root) == FILES


@pytest.mark.asyncio
async def test_existing_local_content_is_kept_and_storage_is_not_asked(restore, client, root):
    (root / "a.txt").write_bytes(b"local")

    assert await restore() == LOCAL_CONTENT
    assert _files(root) == {"a.txt": b"local"}
    assert client.list_calls == []


@pytest.mark.asyncio
@pytest.mark.parametrize("download_fails", [False, True])
async def test_local_content_written_during_the_download_is_kept(restore, client, session, root, download_fails):
    def download(_config, *, object_key):
        (root / "a.txt").write_bytes(b"local")
        if download_fails:
            raise ConnectionError("connection lost")
        return client.objects[object_key]

    result = await restore(get_object_func=download)

    assert result["status"] == ("error" if download_fails else "skipped")
    assert _files(root) == {"a.txt": b"local"}
    assert list(root.parent.iterdir()) == [root]
    assert session.metadata_ == {}


@pytest.mark.asyncio
async def test_local_content_written_during_the_metadata_write_is_kept(restore, fake_db, root):
    async def flush():
        (root / "a.txt").write_bytes(b"local")

    fake_db.flush = flush

    assert await restore() == LOCAL_CONTENT
    assert _files(root) == {"a.txt": b"local"}
    assert list(root.parent.iterdir()) == [root]


@pytest.mark.asyncio
async def test_an_escaping_key_after_a_valid_one_leaves_nothing_behind(restore, client, root):
    client.objects[f"{CURRENT}/b/../../../escaped.txt"] = b"x"

    result = await restore(get_object_func=lambda _config, *, object_key: client.objects[object_key])

    assert result == {"status": "error", "error": "workspace_restore_failed error_type=ValueError"}
    _assert_untouched(root)


@pytest.mark.asyncio
async def test_the_workspace_keeps_its_permissions(restore, root):
    root.chmod(0o750)

    assert (await restore())["status"] == "restored"
    assert stat.S_IMODE(root.stat().st_mode) == 0o750


@pytest.mark.asyncio
@pytest.mark.parametrize("invalid", [["legacy"], "legacy", []])
async def test_invalid_session_metadata_is_reported_and_never_replaced(restore, session, root, invalid):
    session.metadata_ = invalid

    assert await restore() == {"status": "error", "error": "workspace_restore_failed error_type=TypeError"}
    assert session.metadata_ is invalid
    _assert_untouched(root)


@pytest.mark.asyncio
async def test_missing_session_metadata_is_not_invalid(restore, session):
    session.metadata_ = None

    assert (await restore())["status"] == "restored"
    assert session.metadata_ == {"workspace_storage": CONFIG.to_metadata()}


@pytest.mark.asyncio
async def test_a_restore_covers_more_than_one_listing_page(restore, client, root):
    client.objects = {f"{CURRENT}/{number:04}.txt": b"x" for number in range(2001)}

    result = await restore()

    assert (result["status"], result["file_count"]) == ("restored", 2001)
    assert len(_files(root)) == 2001
    assert [call.get("ContinuationToken") for call in client.list_calls] == [None, "1000", "2000"]
    assert {(call["Bucket"], call["Prefix"]) for call in client.list_calls} == {("bucket", CURRENT)}


@pytest.mark.parametrize("token", [None, "same"])
def test_a_truncated_listing_without_progress_is_an_error(token):
    class StuckClient:
        def list_objects_v2(self, **_kwargs):
            return {"Contents": [{"Key": "p/a"}], "IsTruncated": True, "NextContinuationToken": token}

    with pytest.raises(RuntimeError, match="truncated"):
        list_workspace_storage_objects(CONFIG, object_prefix="p", s3_client_factory=StuckClient)


@pytest.mark.asyncio
async def test_a_failure_on_a_later_listing_page_restores_nothing(restore, client, root):
    client.page_size = 2
    first_page = client.list_objects_v2

    def list_objects(**kwargs):
        if "ContinuationToken" in kwargs:
            raise ConnectionError("connection lost")
        return first_page(**kwargs)

    client.list_objects_v2 = list_objects
    assert (await restore())["status"] == "error"
    _assert_untouched(root)

    client.list_objects_v2 = first_page
    assert (await restore())["file_count"] == 3


async def test_workspace_setup_preserves_invalid_metadata_before_binding_a_directory(fake_db, session):
    from app.services.session_workspace.workspace import ensure_session_workspace_root

    invalid = ["legacy"]
    session.metadata_ = invalid
    with pytest.raises(TypeError, match="metadata"):
        await ensure_session_workspace_root(fake_db, session)
    assert session.metadata_ is invalid
