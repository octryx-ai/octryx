"""Translate rows between the native index shape and the portable snapshot shape."""

from __future__ import annotations

from typing import Any

from .traversal import Row


def native_declaration(row: Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "label": row["name"],
        "kind": row["node_type"],
        "path": row["path"],
        "language": "resource",
        "line_start": row.get("line_start"),
        "line_end": row.get("line_end"),
        "qualified_name": row.get("qualified_name"),
        "metadata": row.get("metadata", {}),
    }


def native_edge(row: Row) -> dict[str, Any]:
    return {
        "source": row["source_node_id"],
        "target": row["target_node_id"],
        "kind": row["relation"],
        "confidence": row["confidence"],
        "metadata": {"line": row["line"], "extractor": "configuration"},
    }


def portable_node(row: Row) -> dict[str, Any]:
    """Signatures and parser output stay behind."""
    return {
        "id": row["id"],
        "name": row["label"],
        "node_type": row["kind"],
        "path": row["path"],
        "line_start": row["line"],
        "line_end": row["line_end"],
        "language": row["language"],
        "qualified_name": row.get("qualified_name"),
        "route_path": row.get("metadata", {}).get("route_path"),
    }


def portable_edge(row: Row, number: int) -> dict[str, Any]:
    return {
        "id": f"native:{number}",
        "source_node_id": row["source"],
        "target_node_id": row["target"],
        "relation": row["kind"],
        "line": row.get("metadata", {}).get("line"),
        "confidence": row.get("confidence", "unknown"),
    }
