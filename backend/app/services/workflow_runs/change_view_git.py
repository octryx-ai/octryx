"""The change between two recorded commits, read from the run's working copy without trusting its configuration."""

from __future__ import annotations

import asyncio
import os
import re
from dataclasses import dataclass, replace
from pathlib import Path

from octryx_code_intelligence import read_diff

from . import safe_git
from .change_view_files import (
    MAX_FILES,
    WITHHELD_BINARY,
    WITHHELD_LIMIT,
    WITHHELD_SPECIAL,
    WITHHELD_TOO_LARGE,
    WITHHELD_UNREADABLE,
    ChangedFile,
    path_refusal,
)
from .platform.repo_ref import EMPTY_TREE

REASON_BASE_MISSING = "base_commit_missing"
REASON_HEAD_MISSING = "head_commit_missing"
REASON_NOT_DESCENDED = "head_not_descended_from_base"
REASON_GIT_FAILED = "git_read_failed"

MAX_BLOB_BYTES = 512_000
MAX_TOTAL_BYTES = 8_000_000
MAX_PATHSPEC_CHARS = 100_000
FULL_SHA = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})")
_NO_BLOB = re.compile(r"0+")
_REGULAR = frozenset({"000000", "100644", "100755"})
_STATUS = {"A": "added", "D": "deleted", "M": "modified"}
# Every format option the working copy's own ``.git/config`` could change is named here.
_DIFF = ("diff", "--no-color", "--no-ext-diff", "--no-textconv", "--no-renames", "--no-relative", "--submodule=short",
         "--ignore-submodules=none", "--src-prefix=a/", "--dst-prefix=b/", "-O/dev/null")
_PATCH = ("--patch", "-U3", "--inter-hunk-context=0")


@dataclass(frozen=True, slots=True)
class _Entry:
    path: str
    status: str
    regular: bool
    blobs: tuple[str, ...]


async def _git(root: Path, *args: str, stdin: bytes | None = None) -> tuple[int, str, str]:
    # A replace ref or a lazy fetch of the working copy could swap what a recorded commit contains.
    env = {**os.environ, "GIT_NO_REPLACE_OBJECTS": "1", "GIT_NO_LAZY_FETCH": "1"}
    return await safe_git.git(root, *args, stdin=stdin, env=env)


async def _is_commit(root: Path, sha: str) -> bool:
    return bool(FULL_SHA.fullmatch(sha)) and (await _git(root, "cat-file", "-e", f"{sha}^{{commit}}"))[0] == 0


async def _commits_refusal(root: Path, base: str, head: str) -> str:
    if not await _is_commit(root, head):
        return REASON_HEAD_MISSING
    if base == EMPTY_TREE:
        return ""
    if not await _is_commit(root, base):
        return REASON_BASE_MISSING
    descended = (await _git(root, "merge-base", "--is-ancestor", base, head))[0] == 0
    return "" if descended else REASON_NOT_DESCENDED


def _raw_entries(out: str) -> list[_Entry] | None:
    parts = out.split("\0")
    if parts and not parts[-1]:
        parts.pop()
    if len(parts) % 2:
        return None
    entries = []
    for meta, path in zip(parts[::2], parts[1::2], strict=True):
        fields = meta.removeprefix(":").split(" ")
        if not meta.startswith(":") or len(fields) != 5 or not path:
            return None
        old_mode, new_mode, old_blob, new_blob, status = fields
        entries.append(_Entry(path, _STATUS.get(status, "modified"),
                              {old_mode, new_mode} <= _REGULAR and status in _STATUS,
                              tuple(blob for blob in (old_blob, new_blob) if not _NO_BLOB.fullmatch(blob))))
    return entries


def _counts(out: str) -> dict[str, tuple[int, int] | None]:
    counts: dict[str, tuple[int, int] | None] = {}
    for record in out.split("\0"):
        parts = record.split("\t", 2)
        if len(parts) == 3:
            added, removed, path = parts
            counts[path] = (int(added), int(removed)) if added.isdigit() and removed.isdigit() else None
    return counts


async def _blob_sizes(root: Path, entries: list[_Entry]) -> dict[str, int]:
    blobs = list(dict.fromkeys(blob for entry in entries if entry.regular for blob in entry.blobs))
    if not blobs:
        return {}
    code, out, _err = await _git(root, "cat-file", "--batch-check=%(objectname) %(objecttype) %(objectsize)",
                                 stdin=("\n".join(blobs) + "\n").encode())
    sizes = {}
    for line in out.splitlines() if code == 0 else ():
        fields = line.split(" ")
        if len(fields) == 3 and fields[1] == "blob" and fields[2].isdigit():
            sizes[fields[0]] = int(fields[2])
    return sizes


def _listed(entry: _Entry, counts: dict[str, tuple[int, int] | None], sizes: dict[str, int]) -> ChangedFile:
    counted = counts.get(entry.path)
    withheld = path_refusal((entry.path,))
    if withheld is None and not entry.regular:
        withheld = WITHHELD_SPECIAL
    elif withheld is None and any(blob not in sizes for blob in entry.blobs):
        withheld = WITHHELD_UNREADABLE
    elif withheld is None and any(sizes[blob] > MAX_BLOB_BYTES for blob in entry.blobs):
        withheld = WITHHELD_TOO_LARGE
    elif withheld is None and counted is None:
        withheld = WITHHELD_BINARY if entry.path in counts else WITHHELD_UNREADABLE
    return ChangedFile(None if entry.status == "added" else entry.path,
                       None if entry.status == "deleted" else entry.path, entry.status,
                       counted[0] if counted else None, counted[1] if counted else None, (), withheld)


def _within_limits(files: list[ChangedFile], entries: list[_Entry], sizes: dict[str, int]) -> list[ChangedFile]:
    # The sizes bound what git may print before anything is read into memory.
    total = chars = 0
    kept = []
    for index, (file, entry) in enumerate(zip(files, entries, strict=True)):
        if file.withheld is None:
            size = sum(sizes[blob] for blob in entry.blobs)
            if index >= MAX_FILES or total + size > MAX_TOTAL_BYTES or chars + len(entry.path) > MAX_PATHSPEC_CHARS:
                file = replace(file, withheld=WITHHELD_LIMIT)
            else:
                total, chars = total + size, chars + len(entry.path)
        kept.append(file)
    return kept


async def _with_hunks(root: Path, base: str, head: str, files: list[ChangedFile]) -> list[ChangedFile] | None:
    wanted = [file.paths[0] for file in files if file.withheld is None]
    if not wanted:
        return files
    code, text, _err = await _git(root, "--literal-pathspecs", *_DIFF, *_PATCH, base, head, "--", *wanted)
    if code != 0:
        return None
    diff = await asyncio.to_thread(read_diff, text)
    if not diff.complete:
        return None
    read = {file.path: file for file in diff.files}
    result = []
    for file in files:
        if file.withheld is None:
            found = read.get(file.paths[0])
            file = (replace(file, hunks=found.hunks) if found is not None and found.complete
                    else replace(file, withheld=WITHHELD_UNREADABLE))
        result.append(file)
    return result


async def read_commits(root: Path, base: str, head: str) -> tuple[list[ChangedFile] | None, str]:
    if refused := await _commits_refusal(root, base, head):
        return None, refused
    raw_code, raw, _err = await _git(root, *_DIFF, "--raw", "--no-abbrev", "-z", base, head, "--")
    stat_code, stat, _err = await _git(root, *_DIFF, "--numstat", "-z", base, head, "--")
    entries = _raw_entries(raw) if raw_code == 0 and stat_code == 0 else None
    if entries is None:
        return None, REASON_GIT_FAILED
    counts, sizes = _counts(stat), await _blob_sizes(root, entries)
    listed = _within_limits([_listed(entry, counts, sizes) for entry in entries], entries, sizes)
    files = await _with_hunks(root, base, head, listed)
    return (files, "") if files is not None else (None, REASON_GIT_FAILED)


__all__ = ["FULL_SHA", "read_commits"]
