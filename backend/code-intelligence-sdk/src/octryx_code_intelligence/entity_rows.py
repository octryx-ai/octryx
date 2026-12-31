"""Bounded, deduplicated entity nodes and edges."""

from __future__ import annotations

import hashlib
from typing import Any


class EntityLimitError(Exception):
    """The entity or edge limit is reached."""


class EntityRows:
    def __init__(self, *, max_nodes: int, max_edges: int) -> None:
        self.max_nodes, self.max_edges = max_nodes, max_edges
        self.nodes: dict[str, dict[str, Any]] = {}
        self.edges: dict[str, dict[str, Any]] = {}
        self.warnings: dict[str, None] = {}

    def node(self, path: str, kind: str, name: str, label: str, key: str, start: int, end: int) -> tuple[str, bool]:
        """Add a node unless the same file already declares it; report whether it is new."""
        # Hashed because hosts store identifiers in bounded columns.
        node_id = f"{kind}:{_digest(path, kind, key)}"
        if node_id in self.nodes:
            return node_id, False
        if len(self.nodes) >= self.max_nodes:
            raise EntityLimitError
        self.nodes[node_id] = {
            "id": node_id,
            "path": path,
            "name": name,
            "qualified_name": label,
            "node_type": kind,
            "line_start": start,
            "line_end": max(start, end),
        }
        return node_id, True

    def edge(self, source: str, target: str, relation: str, line: int) -> None:
        edge_id = f"edge:{_digest('entity', source, target, relation)}"
        if source == target or edge_id in self.edges:
            return
        if len(self.edges) >= self.max_edges:
            raise EntityLimitError
        self.edges[edge_id] = {
            "id": edge_id,
            "source_node_id": source,
            "target_node_id": target,
            "relation": relation,
            "confidence": "EXTRACTED",
            "line": line,
        }

    def unresolved(self, path: str, line: int) -> None:
        self.warnings[f"unresolved SQL reference: {path}:{line}"] = None


def _digest(*parts: str) -> str:
    return hashlib.sha256("\0".join(parts).encode("utf-8", "surrogatepass")).hexdigest()[:32]
