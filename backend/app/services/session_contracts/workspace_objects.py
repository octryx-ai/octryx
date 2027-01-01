"""Where a session workspace's files live in object storage: the storage settings and the object keys. Reading and
writing the objects stays with ``session_workspace.workspace_storage``."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Any, Literal

WorkspaceStorageBackend = Literal["disabled", "filesystem", "s3"]

DEFAULT_SESSION_WORKSPACE_STORAGE_BACKEND: WorkspaceStorageBackend = "disabled"
SESSION_WORKSPACE_OBJECT_SCOPE = "sessions"
_ALLOWED_BACKENDS: set[str] = {"disabled", "filesystem", "s3"}
_SAFE_OBJECT_SEGMENT_PATTERN = re.compile(r"[^A-Za-z0-9._-]+")


@dataclass(frozen=True)
class SessionWorkspaceStorageConfig:
    backend: WorkspaceStorageBackend = DEFAULT_SESSION_WORKSPACE_STORAGE_BACKEND
    bucket: str = ""
    prefix: str = ""

    @property
    def enabled(self) -> bool:
        return self.backend != "disabled"

    def to_metadata(self) -> dict[str, str]:
        payload = {
            "backend": self.backend,
            "prefix": self.prefix,
            "object_scope": SESSION_WORKSPACE_OBJECT_SCOPE,
        }
        if self.bucket:
            payload["bucket"] = self.bucket
        return payload


def normalize_workspace_storage_backend(value: Any) -> WorkspaceStorageBackend:
    backend = str(value or DEFAULT_SESSION_WORKSPACE_STORAGE_BACKEND).strip().lower()
    if backend not in _ALLOWED_BACKENDS:
        return DEFAULT_SESSION_WORKSPACE_STORAGE_BACKEND
    return backend  # type: ignore[return-value]


def normalize_workspace_storage_prefix(value: Any) -> str:
    raw = str(value or "").strip().replace("\\", "/")
    if not raw:
        return ""
    if not raw.strip("/"):
        return ""
    if raw.startswith("/"):
        raise ValueError("Workspace storage prefix must be relative")
    return _normalize_posix_relative_path(raw, allow_empty=True)


def normalize_workspace_object_relative_path(value: Any) -> str:
    return _normalize_posix_relative_path(str(value or "").strip().replace("\\", "/"), allow_empty=False)


def _normalize_posix_relative_path(value: str, *, allow_empty: bool) -> str:
    if not value:
        if allow_empty:
            return ""
        raise ValueError("Workspace object path is required")
    path = PurePosixPath(value)
    if path.is_absolute():
        raise ValueError("Workspace object path must be relative")
    parts = path.parts
    if any(part in {"", ".", ".."} for part in parts):
        raise ValueError("Workspace object path must not contain empty, current, or parent segments")
    return path.as_posix().strip("/")


def safe_workspace_object_segment(value: Any, *, fallback: str = "unknown") -> str:
    cleaned = _SAFE_OBJECT_SEGMENT_PATTERN.sub("-", str(value or "").strip()).strip("-.")
    return cleaned or fallback


def session_workspace_object_prefix(config: SessionWorkspaceStorageConfig, *, session_id: str) -> str:
    session_segment = safe_workspace_object_segment(session_id, fallback="session")
    base = f"{SESSION_WORKSPACE_OBJECT_SCOPE}/{session_segment}"
    return f"{config.prefix}/{base}" if config.prefix else base


def workspace_current_object_key(
    config: SessionWorkspaceStorageConfig,
    *,
    session_id: str,
    relative_path: str,
) -> str:
    path = normalize_workspace_object_relative_path(relative_path)
    return f"{session_workspace_object_prefix(config, session_id=session_id)}/workspace/current/{path}"


def workspace_snapshot_object_key(
    config: SessionWorkspaceStorageConfig,
    *,
    session_id: str,
    revision: str,
    relative_path: str,
) -> str:
    revision_segment = safe_workspace_object_segment(revision, fallback="revision")
    path = normalize_workspace_object_relative_path(relative_path)
    return f"{session_workspace_object_prefix(config, session_id=session_id)}/snapshots/{revision_segment}/{path}"


def workspace_event_object_key(
    config: SessionWorkspaceStorageConfig,
    *,
    session_id: str,
    event_id: str,
) -> str:
    event_segment = safe_workspace_object_segment(event_id, fallback="event")
    return f"{session_workspace_object_prefix(config, session_id=session_id)}/events/{event_segment}.json"


def workspace_manifest_object_key(config: SessionWorkspaceStorageConfig, *, session_id: str) -> str:
    return f"{session_workspace_object_prefix(config, session_id=session_id)}/manifest.json"


def normalize_workspace_storage_object_key(value: Any) -> str:
    return _normalize_posix_relative_path(str(value or "").strip().replace("\\", "/"), allow_empty=False)


__all__ = [
    "DEFAULT_SESSION_WORKSPACE_STORAGE_BACKEND",
    "SESSION_WORKSPACE_OBJECT_SCOPE",
    "SessionWorkspaceStorageConfig",
    "WorkspaceStorageBackend",
    "normalize_workspace_object_relative_path",
    "normalize_workspace_storage_backend",
    "normalize_workspace_storage_object_key",
    "normalize_workspace_storage_prefix",
    "safe_workspace_object_segment",
    "session_workspace_object_prefix",
    "workspace_current_object_key",
    "workspace_event_object_key",
    "workspace_manifest_object_key",
    "workspace_snapshot_object_key",
]
