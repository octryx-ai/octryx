"""Session workspace settings: storage backend and prefix normalization, and the sync defaults."""

from __future__ import annotations

from pathlib import PurePosixPath
from typing import Any, Literal

WorkspaceStorageBackend = Literal["disabled", "filesystem", "s3"]

DEFAULT_SESSION_WORKSPACE_STORAGE_BACKEND: WorkspaceStorageBackend = "disabled"
_ALLOWED_BACKENDS: set[str] = {"disabled", "filesystem", "s3"}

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


def normalize_workspace_storage_backend(value: Any) -> WorkspaceStorageBackend:
    backend = str(value or DEFAULT_SESSION_WORKSPACE_STORAGE_BACKEND).strip().lower()
    if backend not in _ALLOWED_BACKENDS:
        return DEFAULT_SESSION_WORKSPACE_STORAGE_BACKEND
    return backend  # type: ignore[return-value]


def normalize_workspace_storage_prefix(value: Any) -> str:
    raw = str(value or "").strip().replace("\\", "/")
    if not raw.strip("/"):
        return ""
    path = PurePosixPath(raw)
    if path.is_absolute():
        raise ValueError("Workspace storage prefix must be relative")
    if ".." in path.parts:
        raise ValueError("Workspace object path must not contain empty, current, or parent segments")
    return path.as_posix().strip("/")


__all__ = [
    "DEFAULT_SESSION_WORKSPACE_STORAGE_BACKEND",
    "DEFAULT_SYNC_EXCLUDED_DIRS",
    "DEFAULT_SYNC_EXCLUDED_GLOBS",
    "DEFAULT_SYNC_MAX_FILE_COUNT",
    "WorkspaceStorageBackend",
    "normalize_workspace_storage_backend",
    "normalize_workspace_storage_prefix",
]
