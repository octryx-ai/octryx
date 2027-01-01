"""Which local files belong to a workspace: the root boundary, the sync policy's filters, the file snapshot and which
files are really gone."""

from __future__ import annotations

import fnmatch
import os
import stat
from collections.abc import Iterable
from pathlib import Path

from ..session_contracts.workspace_objects import normalize_workspace_object_relative_path
from ..session_contracts.workspace_sync_policy import WorkspaceSyncPolicy


def path_within_root(root: Path, candidate: Path) -> bool:
    resolved_root = root.resolve()
    resolved_candidate = candidate.resolve()
    return resolved_candidate == resolved_root or resolved_root in resolved_candidate.parents


def is_excluded_from_sync(root: Path, path: Path, *, policy: WorkspaceSyncPolicy) -> bool:
    try:
        relative = path.relative_to(root)
    except ValueError:
        return True
    relative_text = relative.as_posix()
    if any(part in policy.excluded_dirs for part in relative.parts):
        return True
    if any(
        fnmatch.fnmatch(relative_text, pattern) or fnmatch.fnmatch(path.name, pattern)
        for pattern in policy.excluded_globs
    ):
        return True
    return bool(policy.max_file_size_bytes and path.stat().st_size > policy.max_file_size_bytes)


# Only regular files are mirrored. A symlink is never one: its target inside the root is selected under its own path.
def _selected_file_state(root: Path, path: Path, *, policy: WorkspaceSyncPolicy) -> tuple[int, int] | None:
    try:
        state = path.lstat()
        if not stat.S_ISREG(state.st_mode) or is_excluded_from_sync(root, path, policy=policy):
            return None
        if not path_within_root(root, path):
            return None
    except OSError:
        return None
    return state.st_mtime_ns, state.st_size


def capture_workspace_file_snapshot(
    workspace_root: str | Path | None,
    *,
    policy: WorkspaceSyncPolicy | None = None,
) -> dict[str, tuple[int, int]]:
    if not workspace_root:
        return {}
    root = Path(workspace_root).expanduser().resolve()
    if not os.path.isdir(root):
        return {}
    sync_policy = policy or WorkspaceSyncPolicy()
    snapshot: dict[str, tuple[int, int]] = {}
    paths = (Path(directory, name) for directory, _subdirectories, names in os.walk(root) for name in names)
    for path in sorted(paths, key=lambda item: item.as_posix()):
        if len(snapshot) >= sync_policy.max_file_count:
            break
        state = _selected_file_state(root, path, policy=sync_policy)
        if state is not None:
            snapshot[path.relative_to(root).as_posix()] = state
    return snapshot


def _is_gone(root: Path, relative_path: str) -> bool:
    path = root / relative_path
    try:
        if not stat.S_ISDIR(path.lstat().st_mode):  # a directory in its place means the file is gone
            return False
    except (FileNotFoundError, NotADirectoryError):
        pass
    return path_within_root(root, path)


# Object keys are normalized, so the file the key stands for must be gone as well as the named file.
def _is_proven_gone(root: Path, relative_path: str) -> bool:
    try:
        mirrored_path = normalize_workspace_object_relative_path(relative_path)
        return all(_is_gone(root, candidate) for candidate in {relative_path, mirrored_path})
    except (OSError, ValueError):  # unreadable, or not a path inside the workspace: nothing is proven
        return False


# Missing from a snapshot is no proof: filters, limits and read errors also leave out files that still exist.
def vanished_workspace_paths(root: Path, relative_paths: Iterable[str]) -> list[str]:
    vanished = [relative_path for relative_path in sorted(relative_paths) if _is_proven_gone(root, relative_path)]
    return vanished if os.path.isdir(root) else []  # checked last: the root may disappear during the checks


__all__ = [
    "capture_workspace_file_snapshot",
    "is_excluded_from_sync",
    "path_within_root",
    "vanished_workspace_paths",
]
