"""Remote git calls of the WIP save: at the deadline or a cancellation the whole git process tree ends."""

from __future__ import annotations

import asyncio
from collections.abc import Mapping
from pathlib import Path

from ..execution_runtime.process_tree import communicate_within_deadline, process_group_spawn_kwargs
from . import safe_git


async def remote_git(root: Path, *args: str, env: Mapping[str, str] | None = None) -> tuple[int, str, str]:
    # A push left running would still write after its event was replayed on another connection.
    try:
        process = await asyncio.create_subprocess_exec(
            "git", *safe_git.SAFE_CONFIG, *safe_git.IDENTITY, *args, cwd=str(root), env=safe_git.git_env(env),
            stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
            **process_group_spawn_kwargs())
    except OSError:
        return 1, "", "git_unavailable"
    output = await communicate_within_deadline(process, timeout_sec=safe_git.TIMEOUT)
    if output.timed_out:
        return 1, "", "git_timeout"
    return int(process.returncode or 0), output.stdout.decode(errors="replace"), output.stderr.decode(errors="replace")


__all__ = ["remote_git"]
