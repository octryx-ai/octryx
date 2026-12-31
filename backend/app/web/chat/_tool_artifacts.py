"""Serialize the artifacts that tool calls report and the workspace files they wrote."""

from __future__ import annotations

import mimetypes
import re
from pathlib import Path

from ...models import ToolCall
from ...services.workspace_root_service import (
    chat_upload_root,
    office_template_upload_root,
    path_within_root,
    resolve_app_workspace_root,
    safe_upload_name,
)
from ..artifact_urls import artifact_preview_url, workspace_artifact_url
from ._workspace_files import build_workspace_file_payload

__all__ = ["serialize_session_workspace_files", "serialize_tool_artifacts"]

_ARTIFACT_LINE_PATTERN = re.compile(r"(?i)(?:saved\s+(?:as|to)|written\s+to)\s*:\s*(.+)")
_DIAGRAM_TOOLS = {"create_diagram", "edit_diagram", "append_diagram"}


def _reported_diagram(result: dict) -> dict | None:
    preview = result.get("preview") if isinstance(result.get("preview"), dict) else {}
    compact = preview.get("compact_result")
    effective = compact if isinstance(compact, dict) and compact else result
    diagram_id = str(effective.get("diagram_id") or "").strip()
    diagram_xml = str(effective.get("diagram_xml") or "").strip()
    if not (diagram_id and diagram_xml):
        return None
    title = str(effective.get("title") or "Diagram").strip() or "Diagram"
    return {
        "name": f"{safe_upload_name(title)}.drawio",
        "path": f"diagram://{diagram_id}",
        "media_type": "text/html",
        "size_bytes": result.get("payload_size_bytes") or len(diagram_xml.encode("utf-8")),
        "url": artifact_preview_url(f"diagram://{diagram_id}"),
    }


def _reported_artifacts(tool_call: ToolCall) -> list:
    result = tool_call.result if isinstance(tool_call.result, dict) else {}
    artifacts = list(result.get("artifacts") or [])
    if str(tool_call.tool_name or "").strip() in _DIAGRAM_TOOLS and (diagram := _reported_diagram(result)):
        artifacts.append(diagram)
    if artifacts:
        return artifacts
    lines = str(result.get("stdout") or "").splitlines()
    matches = (_ARTIFACT_LINE_PATTERN.search(line.strip()) for line in lines)
    return [{"path": match.group(1).strip().strip("'\"")} for match in matches if match]


def _diagram_payload(artifact: dict, path: str) -> dict:
    return {
        "name": artifact.get("name") or "diagram.drawio",
        "path": path,
        "mediaType": str(artifact.get("media_type") or "text/html").strip() or "text/html",
        "sizeBytes": artifact.get("size_bytes"),
        "url": artifact.get("url") or artifact_preview_url(path),
    }


def _file_payload(artifact: dict, path: str, workspace_root: Path | None) -> dict | None:
    app_root = resolve_app_workspace_root()
    base = workspace_root or app_root
    candidate = Path(path).expanduser()
    resolved = candidate.resolve() if candidate.is_absolute() else (base / candidate).resolve()
    allowed = (app_root, base, chat_upload_root(), office_template_upload_root())
    if not any(path_within_root(resolved, root) for root in allowed) or not resolved.is_file():
        return None
    return {
        "name": artifact.get("name") or resolved.name,
        "path": str(resolved),
        "mediaType": artifact.get("media_type") or mimetypes.guess_type(str(resolved))[0] or "application/octet-stream",
        "sizeBytes": artifact.get("size_bytes") or resolved.stat().st_size,
        "url": workspace_artifact_url(str(resolved)),
    }


def serialize_tool_artifacts(tool_call: ToolCall, *, workspace_root: Path | None = None) -> list[dict]:
    serialized: dict[str, dict] = {}
    for artifact in _reported_artifacts(tool_call):
        path = str(artifact.get("path") or "").strip() if isinstance(artifact, dict) else ""
        if not path:
            continue
        if path.startswith("diagram://"):
            payload = _diagram_payload(artifact, path)
        else:
            payload = _file_payload(artifact, path, workspace_root)
        if payload is not None:
            serialized.setdefault(payload["path"], payload)
    return list(serialized.values())


def serialize_session_workspace_files(tool_calls: list[ToolCall], *, workspace_root: Path | None = None) -> list[dict]:
    files_by_path: dict[str, dict] = {}
    for tool_call in tool_calls:
        for artifact in serialize_tool_artifacts(tool_call, workspace_root=workspace_root):
            path = str(artifact.get("path") or "").strip()
            if not path:
                continue
            existing = files_by_path.get(path)
            resolved_path = Path(path).resolve()
            relative_workspace_root = (
                workspace_root if workspace_root and path_within_root(resolved_path, workspace_root) else None
            )
            payload = build_workspace_file_payload(
                artifact={**artifact, "url": artifact.get("url") or workspace_artifact_url(path)},
                tool_name=tool_call.tool_name or "",
                created_at=tool_call.created_at,
                workspace_root=relative_workspace_root,
            )
            if existing is None or str(payload["createdAt"] or "") > str(existing.get("createdAt") or ""):
                files_by_path[path] = payload
    return sorted(
        files_by_path.values(),
        key=lambda item: (str(item.get("createdAt") or ""), str(item.get("name") or "").lower()),
        reverse=True,
    )
