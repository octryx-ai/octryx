"""Reject unreadable graph artifacts before any publication side effects."""

import json
from pathlib import Path
from typing import Any

from .resource_diagnostics import has_valid_resource_diagnostics

_REQUIRED_ROW_KEYS = {"nodes": ("id",), "edges": ("source", "target"), "unresolved_references": ()}


class CodeGraphArtifactError(RuntimeError):
    pass


def _load_persisted_payload(artifact: dict[str, Any]) -> dict[str, Any]:
    payload = artifact.get("graph_payload")
    if payload is None or payload == {}:
        graph_path = str(artifact.get("graph_path") or "").strip()
        if not graph_path:
            raise CodeGraphArtifactError("The code graph artifact has neither a payload nor a path")
        try:
            payload = json.loads(Path(graph_path).read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise CodeGraphArtifactError("The code graph artifact could not be read") from exc
    if not _is_graph_payload(payload):
        raise CodeGraphArtifactError("The code graph artifact is malformed")
    return payload


def _is_graph_payload(payload: Any) -> bool:
    if not isinstance(payload, dict) or not has_valid_resource_diagnostics(payload):
        return False
    rows = {"unresolved_references": [], **payload}
    return all(
        isinstance(rows.get(name), list)
        and all(isinstance(row, dict) and all(str(row.get(key) or "").strip() for key in keys) for row in rows[name])
        for name, keys in _REQUIRED_ROW_KEYS.items()
    )
