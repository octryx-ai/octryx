"""Which workspace files are mirrored into durable storage when nothing else is configured."""

from __future__ import annotations

from dataclasses import dataclass

DEFAULT_SYNC_EXCLUDED_DIRS = frozenset(
    {
        ".git",
        ".mypy_cache",
        ".next",
        ".pytest_cache",
        ".ruff_cache",
        ".venv",
        "__pycache__",
        "build",
        "dist",
        "node_modules",
        "target",
        "venv",
    }
)
DEFAULT_SYNC_EXCLUDED_GLOBS = frozenset({".DS_Store", "*.pyc"})
DEFAULT_SYNC_MAX_FILE_COUNT = 5000


@dataclass(frozen=True)
class WorkspaceSyncPolicy:
    excluded_dirs: frozenset[str] = DEFAULT_SYNC_EXCLUDED_DIRS
    excluded_globs: frozenset[str] = DEFAULT_SYNC_EXCLUDED_GLOBS
    max_file_size_bytes: int = 0
    max_file_count: int = DEFAULT_SYNC_MAX_FILE_COUNT


__all__ = [
    "DEFAULT_SYNC_EXCLUDED_DIRS",
    "DEFAULT_SYNC_EXCLUDED_GLOBS",
    "DEFAULT_SYNC_MAX_FILE_COUNT",
    "WorkspaceSyncPolicy",
]
