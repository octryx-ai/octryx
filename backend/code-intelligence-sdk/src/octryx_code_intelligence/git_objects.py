"""Bounded, read-only git commands against a trusted local repository."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import threading
from pathlib import Path
from typing import IO

GIT_TIMEOUT_SECONDS = 120
MAX_PATH_CHARS = 1_024
COMMIT_ID = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?")
_GIT_OPTIONS = (
    "--no-pager",
    "-c", f"core.hooksPath={os.devnull}",
    "-c", f"core.attributesFile={os.devnull}",
    "-c", "core.fsmonitor=false",
    "-c", "diff.external=",
    "-c", "protocol.allow=never",
    "-c", "safe.bareRepository=explicit",
)  # fmt: skip


class InputError(ValueError):
    """The requested input is unusable; the message never contains file contents."""


def _git_env() -> dict[str, str]:
    # An allowlist: inherited GIT_* variables could redirect the repository or run commands.
    env = {key: os.environ[key] for key in ("PATH", "SYSTEMROOT", "TMPDIR", "TEMP", "TMP") if key in os.environ}
    return env | {
        "HOME": os.devnull,
        "LC_ALL": "C",
        "GIT_ALLOW_PROTOCOL": "none",
        "GIT_ATTR_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_NO_LAZY_FETCH": "1",
        "GIT_NO_REPLACE_OBJECTS": "1",
        "GIT_OPTIONAL_LOCKS": "0",
        "GIT_TERMINAL_PROMPT": "0",
    }


def run_git(repo: Path, *args: str, limit: int, stdin: IO[bytes] | None = None) -> bytes:
    """Return the complete output of one git command, or fail; never a cut-off result."""
    binary = shutil.which("git")
    if binary is None:
        raise InputError("git is not installed")
    command = [os.path.abspath(binary), "-C", str(repo), *_GIT_OPTIONS, *args]
    with subprocess.Popen(
        command,
        stdin=subprocess.DEVNULL if stdin is None else stdin,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        env=_git_env(),
    ) as process:
        assert process.stdout is not None
        timer = threading.Timer(GIT_TIMEOUT_SECONDS, process.kill)
        timer.start()
        try:
            output = process.stdout.read(limit + 1)
            if len(output) > limit:
                process.kill()
                raise InputError(f"git {args[0]} output exceeds {limit} bytes")
            code = process.wait()
        finally:
            timer.cancel()
    if code != 0:
        raise InputError(f"git {args[0]} failed or timed out")
    return output


def resolve_commit(repo: Path, revision: str) -> str:
    if not revision or revision.startswith("-") or not revision.isprintable():
        raise InputError("invalid revision")
    try:
        output = run_git(repo, "rev-parse", "--verify", "--quiet", f"{revision}^{{commit}}", limit=1_000)
    except InputError as error:
        raise InputError(f"cannot resolve revision {revision!r} in the repository") from error
    commit = output.decode("ascii", "replace").strip()
    if not COMMIT_ID.fullmatch(commit):
        raise InputError(f"revision {revision!r} is not a single commit")
    return commit


__all__ = ["COMMIT_ID"]
