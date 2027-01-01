"""Convert the native language index to portable rows without signatures, literals or parser output."""

from collections.abc import Mapping
from pathlib import PurePosixPath

from .formats import CODE_SUFFIXES
from .native.extract import extract_native
from .native.outline_java import TreeSitterParser, tree_sitter_java
from .resources import MAX_FILE_CHARS, MAX_TOTAL_CHARS
from .row_shapes import portable_edge, portable_node

_LANGUAGES = {
    ".py": "python",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".js": "javascript",
    ".jsx": "javascript",
    ".java": "java",
}


def language_graph(files: Mapping[str, str]) -> dict:
    sources = {}
    items = []
    warnings = []
    remaining = MAX_TOTAL_CHARS
    for path, text in sorted(files.items()):
        suffix = PurePosixPath(path).suffix.lower()
        if suffix not in _LANGUAGES:
            if suffix in CODE_SUFFIXES:
                warnings.append(f"file-level coverage only: {suffix}")
            continue
        if len(text) > min(MAX_FILE_CHARS, remaining):
            warnings.append(f"source limit reached: {path}")
            continue
        remaining -= len(text)
        if suffix == ".java" and (tree_sitter_java is None or TreeSitterParser is None):
            warnings.append("Java fallback outline: install the java extra for Tree-sitter")
        if suffix in {".js", ".jsx", ".ts", ".tsx"}:
            warnings.append("Script extraction uses static patterns and may omit dynamic references")
        items.append({"path": path, "language": _LANGUAGES[suffix]})
        sources[path] = text
    if not sources:
        return {"nodes": [], "edges": [], "warnings": warnings}
    graph = extract_native(items, sources)
    nodes = []
    for n in graph["nodes"]:
        if n["kind"] == "file":
            if n["metadata"].get("parse_error"):
                warnings.append(f"parse failure: {n['path']}")
            continue
        nodes.append(portable_node(n))
    edges = [portable_edge(edge, number) for number, edge in enumerate(graph["edges"])]
    if graph["unresolved_references"]:
        warnings.append(f"{len(graph['unresolved_references'])} unresolved imports or calls")
    return {"nodes": nodes, "edges": edges, "warnings": list(dict.fromkeys(warnings))}
