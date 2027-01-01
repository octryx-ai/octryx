"""Validate graph rows before a snapshot accepts them."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from copy import deepcopy

from .traversal import Row


def require_identifier(value: object) -> str:
    if not isinstance(value, str) or not value.strip() or "\x00" in value:
        raise ValueError("expected non-empty identifier")
    return value


def index_rows(rows: Iterable[Row]) -> dict[str, dict]:
    indexed = {}
    for row in rows:
        if not isinstance(row, Mapping):
            raise ValueError("expected graph row")
        key = require_identifier(row.get("id"))
        if key in indexed or row.get("is_current", True) is not True or row.get("is_stale", False) is not False:
            raise ValueError("duplicate or obsolete graph row")
        indexed[key] = deepcopy(dict(row))
    return indexed


def validate_graph(nodes: dict[str, dict], edges: dict[str, dict], *, repository: str, revision: str) -> None:
    """Require canonical paths, valid lines, known endpoints and a single repository revision."""
    for row in nodes.values():
        path = require_identifier(row.get("path"))
        if (
            (len(path) > 1 and path[1] == ":" and path[0].isalpha())
            or any(part in ("", ".", "..") for part in path.split("/"))
            or "\\" in path
        ):
            raise ValueError("expected canonical repository-relative path")
        for field in ("line_start", "line_end"):
            value = row.get(field)
            if value is not None and (type(value) is not int or value < 1):
                raise ValueError("expected positive source line")
        if (row.get("line_end") or 1) < (row.get("line_start") or 1) and row.get("line_end") is not None:
            raise ValueError("reversed line range")
        require_identifier(row.get("node_type"))
    for edge in edges.values():
        require_identifier(edge.get("relation"))
        line = edge.get("line")
        if line is not None and (type(line) is not int or line < 1):
            raise ValueError("expected positive evidence line")
        if any(require_identifier(edge.get(k)) not in nodes for k in ("source_node_id", "target_node_id")):
            raise ValueError("unknown dependency endpoint")
    for row in (*nodes.values(), *edges.values()):
        if row.get("revision", revision) != revision or row.get("repository", repository) != repository:
            raise ValueError("mixed repository or revision")
