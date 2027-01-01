"""The application's workspace root, the upload locations below it, and the containment check for paths."""

from __future__ import annotations

import re
from pathlib import Path

APP_WORKSPACE_ROOT = Path(__file__).resolve().parents[3]


def resolve_app_workspace_root() -> Path:
    return APP_WORKSPACE_ROOT.resolve()


def chat_upload_root() -> Path:
    return (resolve_app_workspace_root() / "uploads" / "chat").resolve()


def office_template_upload_root() -> Path:
    return (resolve_app_workspace_root() / "uploads" / "office-templates").resolve()


def office_template_import_root() -> Path:
    return (office_template_upload_root() / "imports").resolve()


def office_sample_root() -> Path:
    return (resolve_app_workspace_root() / "data" / "office-samples").resolve()


def path_within_root(path: Path, root: Path) -> bool:
    return path.resolve().is_relative_to(root.resolve())


def safe_upload_name(name: str) -> str:
    cleaned = Path(name or "upload.bin").name
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "-", cleaned).strip("-.")
    cleaned = re.sub(r"-+\.", ".", cleaned)
    return cleaned or "upload.bin"


def resolve_workspace_path(workspace_root: str | Path, requested_path: str) -> Path:
    root = Path(workspace_root).resolve()
    candidate = Path(str(requested_path or "").strip()).expanduser()
    resolved = candidate.resolve() if candidate.is_absolute() else (root / candidate).resolve()
    if resolved != root and root not in resolved.parents:
        raise ValueError(f"path must stay inside workspace root: {requested_path}")
    return resolved
