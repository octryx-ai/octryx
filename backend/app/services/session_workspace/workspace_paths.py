"""Names and paths that must stay inside a session workspace."""

from __future__ import annotations

import re
from pathlib import Path

_SAFE_SEGMENT_PATTERN = re.compile(r"[^A-Za-z0-9._-]+")


def safe_segment(value: str) -> str:
    cleaned = _SAFE_SEGMENT_PATTERN.sub("-", str(value or "").strip()).strip("-.")
    return cleaned or "session"


def ensure_path_within_root(root: Path, candidate: Path, *, error_message: str) -> Path:
    resolved = candidate.resolve()
    if root not in resolved.parents and resolved != root:
        raise ValueError(error_message)
    return resolved


def ensure_workspace_path(workspace_root: Path, requested_path: str) -> Path:
    root = workspace_root.resolve()
    raw = str(requested_path or "").strip()
    candidate = Path(raw).expanduser() if raw else root
    if not candidate.is_absolute():
        candidate = root / candidate
    return ensure_path_within_root(root, candidate, error_message="Path must stay inside the session workspace")


__all__ = ["ensure_path_within_root", "ensure_workspace_path", "safe_segment"]
