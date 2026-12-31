"""A workspace setup command must finish cleanup before its event loop closes."""

import asyncio
import sys

import pytest

from app.services.workflow_runs.workspace import server_prepare


@pytest.mark.parametrize("cancel", [False, True])
async def test_setup_reaps_its_child_before_returning(tmp_path, monkeypatch, cancel):
    started = asyncio.Event()
    original = asyncio.create_subprocess_exec
    children = []

    async def capture(*args, **kwargs):
        child = await original(*args, **kwargs)
        children.append(child)
        started.set()
        return child

    monkeypatch.setattr(asyncio, "create_subprocess_exec", capture)
    task = asyncio.create_task(server_prepare._spawn(
        [sys.executable, "-c", "import time; time.sleep(30)"], cwd=tmp_path, env={}, timeout=60 if cancel else 0,
    ))
    try:
        await asyncio.wait_for(started.wait(), timeout=5)
        if cancel:
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
        else:
            assert await task == (124, "timed out after 0 s")
        assert children[0].returncode is not None
    finally:
        for child in children:
            if child.returncode is None:
                try:
                    child.kill()
                except ProcessLookupError:
                    pass
                await child.wait()
