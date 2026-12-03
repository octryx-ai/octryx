"""The app folder as it was at the run's base commit, written from git's objects into a scratch folder: the working
tree, the index and the repository's worktree list stay untouched, and no filter or hook of the checkout runs."""

from __future__ import annotations

import os
import subprocess
import time
from pathlib import Path, PurePosixPath

from .codemap import files as map_files
from .contract_change import SAFE_GIT

GIT_TIMEOUT = 20
# A base tree larger than this is not copied: the review then gets no map facts, never facts of part of the base.
MAX_BASE_BYTES = 256_000_000
REGULAR_MODES = ("100644", "100755")


class BaseTreeError(RuntimeError):
    def __init__(self, reason: str, detail: str = "") -> None:
        super().__init__(f"{reason}: {detail}" if detail else reason)
        self.reason = reason
        self.detail = detail


def _env() -> dict[str, str]:
    return {**os.environ, "GIT_CONFIG_NOSYSTEM": "1"}


def git_lines(cwd: Path, *args: str, timeout: float = GIT_TIMEOUT) -> list[str]:
    try:
        done = subprocess.run([*SAFE_GIT, *args], cwd=cwd, capture_output=True, timeout=timeout, check=False,
                              env=_env())
    except (OSError, subprocess.SubprocessError) as error:
        raise BaseTreeError("git", f"{args[0]}: {type(error).__name__}") from error
    if done.returncode != 0:
        raise BaseTreeError("git", f"{args[0]}: exit {done.returncode}")
    return [name for name in done.stdout.decode("utf-8", "surrogateescape").split("\0") if name]


# Paths relative to the app folder: ls-tree lists from the current folder, like the working tree's map does.
def _entries(app_root: Path, base: str) -> list[tuple[str, str, int]]:
    found = []
    for line in git_lines(app_root, "ls-tree", "-r", "-l", "-z", base, "--", "."):
        meta, _tab, path = line.partition("\t")
        mode, kind, sha, size = (meta.split() + ["", "", "", ""])[:4]
        if kind == "blob" and mode in REGULAR_MODES and size.isdigit() and map_files.kept(path) and \
                not PurePosixPath(path).is_absolute() and ".." not in PurePosixPath(path).parts:
            found.append((path, sha, int(size)))
    return found


def _read_exact(stream, size: int) -> bytes:
    chunks, left = [], size
    while left > 0:
        chunk = stream.read(left)
        if not chunk:
            raise BaseTreeError("git", "cat-file: output ended early")
        chunks.append(chunk)
        left -= len(chunk)
    return b"".join(chunks)


def write_base_tree(app_root: Path, base: str, target: Path, deadline: float) -> int:
    entries = _entries(app_root, base)
    total = sum(size for _path, _sha, size in entries)
    if total > MAX_BASE_BYTES:
        raise BaseTreeError("size", f"the base tree has {total} bytes, more than {MAX_BASE_BYTES}")
    target.mkdir(parents=True, exist_ok=True)
    # cat-file --batch writes the stored bytes: no smudge or text filter of the checkout's config runs.
    process = subprocess.Popen([*SAFE_GIT, "cat-file", "--batch"], cwd=app_root, stdin=subprocess.PIPE,
                               stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=_env())
    try:
        for path, sha, _size in entries:
            if time.monotonic() > deadline:
                raise BaseTreeError("budget")
            process.stdin.write(f"{sha}\n".encode())
            process.stdin.flush()
            header = process.stdout.readline().split()
            if len(header) != 3 or header[1] != b"blob":
                raise BaseTreeError("git", f"cat-file: no blob for {path}")
            data = _read_exact(process.stdout, int(header[2]))
            process.stdout.read(1)
            destination = target / path
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(data)
    finally:
        process.kill()
        process.wait()
    return len(entries)


__all__ = ["BaseTreeError", "MAX_BASE_BYTES", "git_lines", "write_base_tree"]
