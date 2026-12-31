"""Deterministic file-level references between configuration and infrastructure files.

Only complete values that resolve to exactly one supplied path become edges. Results carry
paths, line numbers and fixed relation names, never file content or unresolved values.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from typing import Any

from .diagnostics import cap_warnings
from .resource_paths import MAX_VALUE_CHARS, canonical_path, file_name, is_local, join_path, parent_directory
from .resource_rules import Reference
from .resource_scalars import MAX_DEPTH
from .resource_scan import scan_references
from .template_fields import ScanStopError

MAX_FILES = 20_000
MAX_FILE_CHARS = 1_000_000
MAX_SQL_CHARS = 40_000_000
MAX_TOTAL_CHARS = 128_000_000
MAX_EDGES = 100_000
MAX_WARNINGS = 200


def resource_graph(files: Mapping[str, str]) -> dict[str, Any]:
    """Return file nodes, dependency edges (source depends on target) and warnings."""
    result, _ = scan_resources(files)
    result["warnings"] = cap_warnings(result["warnings"], MAX_WARNINGS)
    return result


def scan_resources(files: Mapping[str, str]) -> tuple[dict[str, Any], bool]:
    """Return the rows of ``resource_graph`` with every distinct warning, and whether input was omitted."""
    warnings: list[str] = []
    index = index_files(files, warnings)
    incomplete = len(index) < len(files)  # Invalid, ambiguous or surplus paths were skipped.
    edges: dict[tuple[str, str, str], tuple[bool, int]] = {}
    remaining = MAX_TOTAL_CHARS
    truncated = False
    for source, text in index.items():
        if truncated:
            break
        if not isinstance(text, str):
            warnings.append(f"content is not text: {source}")
            incomplete = True
            continue
        if len(text) > (MAX_SQL_CHARS if source.lower().endswith(".sql") else MAX_FILE_CHARS):
            warnings.append(f"file too large to scan: {source}")
            incomplete = True
            continue
        if len(text) > remaining:
            warnings.append("total content limit reached; remaining files were not scanned")
            incomplete = True
            break
        remaining -= len(text)
        try:
            for reference in scan_references(source, text.removeprefix("\ufeff"), index):
                if not is_local(reference.value):
                    continue
                target = _resolve(index, source, reference)
                if target is None:
                    if reference.explicit:
                        warnings.append(f"unresolved reference: {source}:{reference.line}")
                    continue
                key = (source, target, reference.relation)
                if target == source:
                    continue
                if key not in edges and len(edges) >= MAX_EDGES:
                    warnings.append("edge limit reached; remaining references were not recorded")
                    truncated = incomplete = True
                    break
                evidence = (reference.inferred, reference.line)
                edges[key] = min(evidence, edges.get(key, evidence))
        except ScanStopError as stop:
            warnings.append(f"{stop}: {source}")
            incomplete = True
    result = {
        "nodes": [_node(path, text) for path, text in index.items()],
        "edges": [dependency_edge(*key, line, inferred) for key, (inferred, line) in sorted(edges.items())],
        "warnings": list(dict.fromkeys(warnings)),
    }
    return result, incomplete


def index_files(
    files: Mapping[str, str], warnings: list[str], *, priority: frozenset[str] = frozenset()
) -> dict[str, str]:
    paths: dict[str, list[str]] = {}
    invalid = 0
    for original in files:
        path = canonical_path(original)
        if path:
            paths.setdefault(path, []).append(original)
        else:
            invalid += 1
    if invalid:
        warnings.append(f"invalid paths skipped: {invalid}")
    ambiguous = sum(len(originals) > 1 for originals in paths.values())
    if ambiguous:
        warnings.append(f"ambiguous duplicate paths skipped: {ambiguous}")
    unique = sorted(path for path, originals in paths.items() if len(originals) == 1)
    if priority and len(unique) > MAX_FILES:
        unique.sort(key=lambda path: path not in priority)
    if len(unique) > MAX_FILES:
        warnings.append(f"file limit reached; files skipped: {len(unique) - MAX_FILES}")
    return {path: files[paths[path][0]] for path in unique[:MAX_FILES]}


def _node(path: str, text: object) -> dict[str, Any]:
    lines = text.count("\n") + (not text.endswith("\n")) if isinstance(text, str) else 1
    return {
        "id": f"file:{path}",
        "path": path,
        "name": file_name(path),
        "node_type": "file",
        "line_start": 1,
        "line_end": max(1, lines),
    }


def dependency_edge(source: str, target: str, relation: str, line: int, inferred: bool = False) -> dict[str, Any]:
    digest = hashlib.sha256("\0".join((source, target, relation)).encode("utf-8", "surrogatepass")).hexdigest()
    return {
        "id": f"edge:{digest[:32]}",
        "source_node_id": f"file:{source}",
        "target_node_id": f"file:{target}",
        "relation": relation,
        "confidence": "INFERRED" if inferred else "EXTRACTED",
        "line": line,
    }


def _resolve(index: Mapping[str, str], source: str, reference: Reference) -> str | None:
    value = reference.value.replace("\\", "/")
    bases = [parent_directory(source) if reference.base is None else reference.base]
    if reference.root_fallback and not value.startswith(("./", "../")):
        bases.append("")
    for base in bases:
        path = join_path(base, value)
        if path is None:
            continue
        if path in index and not value.endswith("/"):
            return path
        manifests = [f"{path}/{name}" if path else name for name in reference.manifests]
        matches = [manifest for manifest in manifests if manifest in index]
        if matches:
            return matches[0] if len(matches) == 1 else None
    return None


__all__ = [
    "MAX_DEPTH",
    "MAX_EDGES",
    "MAX_FILES",
    "MAX_FILE_CHARS",
    "MAX_SQL_CHARS",
    "MAX_TOTAL_CHARS",
    "MAX_VALUE_CHARS",
    "MAX_WARNINGS",
    "dependency_edge",
    "index_files",
    "resource_graph",
]
