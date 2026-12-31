"""Workspace paths and file artifacts for every tool that writes an Office file."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from app.tools.context import ToolContext

from ...services.office.documents import resolve_workspace_path


def workspace_root(context: ToolContext) -> Path:
    return Path(context.workspace_root or Path.cwd()).resolve()


def resolve_path(context: ToolContext, raw_path: str) -> Path:
    return resolve_workspace_path(workspace_root(context), raw_path)


def artifact_for_path(context: ToolContext, resolved: Path) -> dict[str, Any]:
    return {
        "name": resolved.name,
        "path": str(resolved),
        "relative_path": str(resolved.relative_to(workspace_root(context))),
        "media_type": "application/vnd.openxmlformats-officedocument"
        if resolved.suffix.lower() in {".docx", ".xlsx", ".pptx"}
        else "",
        "size_bytes": resolved.stat().st_size if resolved.exists() else 0,
    }
