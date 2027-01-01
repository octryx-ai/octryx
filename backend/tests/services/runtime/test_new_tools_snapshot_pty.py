"""The snapshot service and tools and the PTY service."""

from __future__ import annotations

import sys

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.models import SystemConfig
from app.services.persistent_process_runtime import service as process_runtime
from tests.support.new_tools_support import _Ctx


@pytest_asyncio.fixture
async def stored_hard_sandbox(tmp_path, monkeypatch):
    # The runtime's session factory is process-wide: one left behind by an earlier test may be bound to a connection
    # that test has closed. This database lives exactly as long as the test, and the previous factory is put back.
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'runtime_settings.db'}")
    try:
        async with engine.begin() as connection:
            await connection.run_sync(SystemConfig.__table__.create)
        sessions = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        async with sessions() as session:
            session.add(SystemConfig(key="agent.execution_runtime_sandbox_mode", value="hard"))
            await session.commit()
        with monkeypatch.context() as patch:
            patch.setattr(process_runtime, "_async_session_factory", sessions)
            yield
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_snapshot_create_and_restore(tmp_path):
    pytest.importorskip("subprocess")
    import subprocess

    try:
        subprocess.run(["git", "--version"], check=True, capture_output=True)
    except (FileNotFoundError, subprocess.CalledProcessError):
        pytest.skip("git not available")

    from app.services.snapshot import SnapshotService

    target = tmp_path / "readme.txt"
    target.write_text("original content\n")

    svc = SnapshotService(session_id="test-snap", worktree=str(tmp_path))
    await svc.init()
    sha = await svc.track(label="initial")
    assert len(sha) == 40

    target.write_text("modified content\n")
    (tmp_path / "new_file.txt").write_text("should be deleted on restore\n")

    await svc.restore(sha)

    assert target.read_text() == "original content\n"
    assert not (tmp_path / "new_file.txt").exists()


@pytest.mark.asyncio
async def test_snapshot_diff(tmp_path):
    import subprocess

    try:
        subprocess.run(["git", "--version"], check=True, capture_output=True)
    except (FileNotFoundError, subprocess.CalledProcessError):
        pytest.skip("git not available")

    from app.services.snapshot import SnapshotService

    f = tmp_path / "code.py"
    f.write_text("x = 1\n")

    svc = SnapshotService(session_id="test-diff", worktree=str(tmp_path))
    await svc.init()
    sha = await svc.track(label="before")

    f.write_text("x = 999\n")

    diff = await svc.diff(sha)
    assert "-x = 1" in diff or "x = 1" in diff
    assert "x = 999" in diff


@pytest.mark.asyncio
@pytest.mark.skipif(sys.platform == "win32", reason="PTY not available on Windows")
async def test_pty_create_and_close(stored_hard_sandbox):
    from app.services.pty import PTYManager

    mgr = PTYManager()
    try:
        session = await mgr.create(command="/bin/echo")
        assert session.status == "running"
        assert session.pid > 0
        assert session.master_fd > 0
        assert session.execution_runtime["runtime_kind"] == "pty"
        # Not the default ("compat"): the value was read from the stored row.
        assert session.execution_runtime["sandbox_mode"] == "hard"
        mgr.close(session.id)
        assert session.id not in [s["id"] for s in mgr.list()]
    finally:
        mgr.stop_all()


@pytest.mark.skipif(sys.platform == "win32", reason="PTY not available on Windows")
def test_pty_list_empty():
    from app.services.pty import PTYManager

    mgr = PTYManager()
    assert mgr.list() == []


@pytest.mark.skipif(sys.platform == "win32", reason="PTY not available on Windows")
def test_pty_write_to_closed_session():
    from app.services.pty import PTYManager

    mgr = PTYManager()
    mgr.write("nonexistent-id", "ls\n")


@pytest.mark.asyncio
async def test_snapshot_create_tool_no_db(tmp_path):
    import subprocess

    try:
        subprocess.run(["git", "--version"], check=True, capture_output=True)
    except (FileNotFoundError, subprocess.CalledProcessError):
        pytest.skip("git not available")

    from app.tools.code_impl._code_snapshot import SnapshotCreateTool

    (tmp_path / "file.txt").write_text("hello\n")
    ctx = _Ctx(workspace_root=str(tmp_path), session_id="test-123", db=None)
    result = await SnapshotCreateTool().execute({"label": "test"}, ctx)
    assert "sha" in result
    assert result["status"] == "created"
    assert len(result["sha"]) == 40


@pytest.mark.asyncio
async def test_snapshot_list_tool_no_db():
    from app.tools.code_impl._code_snapshot import SnapshotListTool

    ctx = _Ctx(db=None, session_id="xyz")
    result = await SnapshotListTool().execute({}, ctx)
    assert result["snapshots"] == []
    assert result["count"] == 0
