"""Project joined graph rows onto files. A link's source file depends on its target file."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Mapping
from typing import Any

from .traversal import Row

# Containment is structure. ``tested_by`` points from code to its test, so it is not a dependency of its source.
NOT_DEPENDENCIES = frozenset({"defines", "contains", "tested_by"})
VERIFIED_CONFIDENCE = "EXTRACTED"


def project_files(nodes: Mapping[str, Row], edges: Iterable[Row]) -> dict[str, list[dict[str, Any]]]:
    """Keep every file, and one link per ordered pair of files with a dependency between them.

    A link is verified only when each edge behind it was read directly from source. Inferred, declared and unknown
    evidence leaves the whole link unverified.
    """
    keys = {node_id: (node["repository"], node["revision"], node["path"]) for node_id, node in nodes.items()}
    found: dict[tuple, list[Row]] = {}
    for edge in edges:
        pair = keys[edge["source_node_id"]], keys[edge["target_node_id"]]
        if pair[0] != pair[1] and edge["relation"] not in NOT_DEPENDENCIES:
            found.setdefault(pair, []).append(edge)
    ids = {key: file_id(key) for key in sorted(set(keys.values()))}
    return {
        "files": [
            {"id": file_id, "repository": repository, "revision": revision, "path": path}
            for (repository, revision, path), file_id in ids.items()
        ],
        "links": [
            {
                "source": ids[source],
                "target": ids[target],
                "count": len(rows),
                "verified": all(row.get("confidence") == VERIFIED_CONFIDENCE for row in rows),
                "relations": sorted({row["relation"] for row in rows}),
            }
            for (source, target), rows in sorted(found.items(), key=lambda item: item[0])
        ],
    }


def file_id(key: tuple[str, str, str]) -> str:
    """Name one file by its repository, revision and path."""
    return "file:" + hashlib.sha256(json.dumps(key).encode()).hexdigest()


__all__ = ["NOT_DEPENDENCIES", "VERIFIED_CONFIDENCE", "file_id", "project_files"]
