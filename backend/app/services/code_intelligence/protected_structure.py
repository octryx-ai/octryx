"""Value counts of files excluded from a snapshot for their content, stored outside the source tree."""
# The private file ``protected-{revision}.json`` holds paths and counts only. It is never indexed or listed.

from __future__ import annotations

import json
import os
import re
import stat
from collections.abc import Mapping
from pathlib import Path
from tempfile import TemporaryDirectory

from octryx_code_intelligence.protected_structure import MAX_COUNT

from .snapshot_history import snapshot_revision
from .storage_runtime import repository_storage_dir

_VERSION = 1
_MAX_BYTES = 16_000_000
_MAX_PATH_CHARS = 400
_REVISION = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?")


def write_protected(directory: Path, repository_id: str, revision: str, counts: Mapping[str, int]) -> None:
    # Replace the counts of one revision. Without counts there is no file.
    if not _REVISION.fullmatch(revision):
        raise ValueError("invalid snapshot revision")
    if not all(_valid_path(path) and _valid_count(count) for path, count in counts.items()):
        raise ValueError("invalid protected structure")
    target = directory / f"protected-{revision}.json"
    if not counts:
        target.unlink(missing_ok=True)
        return
    record = {"version": _VERSION, "repository": repository_id, "revision": revision, "files": dict(counts)}
    data = json.dumps(record).encode()
    if len(data) > _MAX_BYTES:
        raise ValueError("protected structure is too large")
    with TemporaryDirectory(dir=directory) as tmp:
        staged = Path(tmp) / "protected.json"
        staged.touch(mode=0o600)
        staged.write_bytes(data)
        staged.replace(target)


def protected_count(repo, revision: str, path: str) -> int | None:
    # The count of an excluded file at exactly the published snapshot, or None.
    if not _valid_path(path):
        return None
    try:
        if not revision or snapshot_revision(repo) != revision:
            return None
        directory = repository_storage_dir(repo.id)
        root = directory / repo.project_id / repo.id / revision
        if Path(repo.repo_root) != root or root.is_symlink() or not root.is_dir():
            return None
        if os.path.lexists(root / path):
            return None  # A published file is readable, so it is not protected.
        record = json.loads(_read_private(directory / f"protected-{revision}.json"))
        if (record["version"], record["repository"], record["revision"]) != (_VERSION, repo.id, revision):
            return None
        count = record["files"].get(path)
    except (OSError, KeyError, TypeError, ValueError, AttributeError, RecursionError):
        return None
    return count if _valid_count(count) else None


def _read_private(path: Path) -> bytes:
    # O_NONBLOCK keeps a planted pipe from blocking the open; the type is checked on the opened file.
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, "rb") as stream:
        if not stat.S_ISREG(os.fstat(descriptor).st_mode):
            raise ValueError("not a regular file")
        data = stream.read(_MAX_BYTES + 1)
    if len(data) > _MAX_BYTES:
        raise ValueError("protected structure is too large")
    return data


def _valid_path(path: object) -> bool:
    if not isinstance(path, str) or not 0 < len(path) <= _MAX_PATH_CHARS:
        return False
    if any(ord(char) < 32 or ord(char) == 127 or char == "\\" for char in path):
        return False
    return all(part not in ("", ".", "..", ".git") for part in path.split("/"))


def _valid_count(count: object) -> bool:
    return type(count) is int and 0 < count <= MAX_COUNT


__all__ = ["protected_count", "write_protected"]
