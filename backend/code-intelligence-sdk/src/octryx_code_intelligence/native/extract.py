"""Deterministic native code graph extraction orchestration."""

from __future__ import annotations

import hashlib
from collections import defaultdict
from typing import Any

from .graph_call_resolution import CallResolver
from .graph_file_metadata import build_file_extraction_metadata
from .graph_imports import (
    build_module_index,
    language_for_file_item,
    resolve_import_target,
)
from .graph_language_extractors import extract_calls, extract_routes, extract_symbols
from .graph_primitives import file_id, unresolved_reference
from .graph_symbol_table import ModuleIndex
from .import_sites import import_sites

__all__ = ["extract_native", "file_node"]


def extract_native(file_items: list[dict[str, Any]], file_texts: dict[str, str]) -> dict:
    module_index = build_module_index(file_items, file_texts)
    python_index = ModuleIndex(file_texts, suffixes=(".py",), package_file="__init__")
    nodes: list[dict[str, Any]] = []
    edges: list[dict[str, Any]] = []
    unresolved: list[dict[str, Any]] = []
    symbol_index: dict[str, list[dict[str, Any]]] = defaultdict(list)
    symbol_by_id: dict[str, dict[str, Any]] = {}

    for item in file_items:
        relative_path = str(item.get("path") or "").strip()
        if not relative_path:
            continue
        language = str(item.get("language") or "").strip() or "unknown"
        text = file_texts[relative_path]
        nodes.append(file_node(relative_path=relative_path, language=language, text=text, item=item))
        for symbol in extract_symbols(relative_path=relative_path, language=language, text=text):
            nodes.append(symbol)
            symbol_by_id[symbol["id"]] = symbol
            _index_symbol(symbol_index, symbol)
            edges.extend(_symbol_edges(relative_path, symbol))

    call_resolver = CallResolver(symbol_by_id=symbol_by_id, file_texts=file_texts)
    for relative_path, text in file_texts.items():
        language = language_for_file_item(file_items, relative_path)
        _append_import_edges(
            edges=edges,
            unresolved=unresolved,
            relative_path=relative_path,
            language=language,
            text=text,
            module_index=module_index,
            python_index=python_index,
        )
        for route in extract_routes(
            relative_path=relative_path, language=language, text=text, symbol_index=symbol_index
        ):
            nodes.append(route["node"])
            edges.append(route["edge"])
        _append_call_edges(
            edges=edges,
            unresolved=unresolved,
            relative_path=relative_path,
            language=language,
            text=text,
            symbol_by_id=symbol_by_id,
            call_resolver=call_resolver,
        )

    return {"nodes": _dedupe_nodes(nodes), "edges": _dedupe_edges(edges), "unresolved_references": unresolved}


def file_node(*, relative_path: str, language: str, text: str, item: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": file_id(relative_path),
        "kind": "file",
        "label": relative_path,
        "language": language,
        "path": relative_path,
        "line_count": int(item.get("line_count") or _line_count(text)),
        "size_bytes": int(item.get("size_bytes") or len(text.encode("utf-8"))),
        "metadata": {
            "extractor": "native",
            "content_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest() if text else "",
            **build_file_extraction_metadata(relative_path=relative_path, language=language, text=text),
        },
    }


def _index_symbol(symbol_index: dict[str, list[dict[str, Any]]], symbol: dict[str, Any]) -> None:
    label = str(symbol.get("label") or "").lower()
    symbol_index[label].append(symbol)
    qualified = str(symbol.get("qualified_name") or "").lower()
    if qualified and qualified != label:
        symbol_index[qualified].append(symbol)


def _symbol_edges(relative_path: str, symbol: dict[str, Any]) -> list[dict[str, Any]]:
    edges = [
        {
            "source": file_id(relative_path),
            "target": symbol["id"],
            "kind": "defines",
            "label": str(symbol.get("label") or ""),
            "confidence": "EXTRACTED",
            "metadata": {"extractor": str(symbol.get("backend") or "native")},
        }
    ]
    parent_id = str(symbol.get("parent_id") or "")
    if parent_id:
        edges.append(
            {
                "source": parent_id,
                "target": symbol["id"],
                "kind": "contains",
                "label": str(symbol.get("label") or ""),
                "confidence": "EXTRACTED",
                "metadata": {"extractor": str(symbol.get("backend") or "native")},
            }
        )
    return edges


def _append_import_edges(
    *,
    edges: list[dict[str, Any]],
    unresolved: list[dict[str, Any]],
    relative_path: str,
    language: str,
    text: str,
    module_index: dict[str, str],
    python_index: ModuleIndex,
) -> None:
    for site in sorted(import_sites(text, language), key=lambda item: (item.candidate, item.line)):
        target = site.target
        resolved_path = resolve_import_target(
            target,
            language=language,
            module_index=module_index,
            python_index=python_index,
            source_path=relative_path,
        )
        if resolved_path and resolved_path != relative_path:
            edges.append(
                {
                    "source": file_id(relative_path),
                    "target": file_id(resolved_path),
                    "kind": "imports",
                    "label": target,
                    "confidence": "INFERRED" if site.candidate else "EXTRACTED",
                    "metadata": {"extractor": "native_imports", "line": site.line},
                }
            )
        elif not resolved_path and not site.optional:
            reason = "import_target_not_found" if target else "dynamic_or_invalid_import"
            if language == "java" and target.endswith(".*"):
                reason = "wildcard_import_unresolved"
            unresolved.append(unresolved_reference(relative_path, target or "<dynamic>", "import", site.line, reason))


def _append_call_edges(
    *,
    edges: list[dict[str, Any]],
    unresolved: list[dict[str, Any]],
    relative_path: str,
    language: str,
    text: str,
    symbol_by_id: dict[str, dict[str, Any]],
    call_resolver: CallResolver,
) -> None:
    for call in extract_calls(relative_path=relative_path, language=language, text=text, symbol_by_id=symbol_by_id):
        edge = call_resolver.edge(call, relative_path=relative_path, language=language)
        if edge:
            edges.append(edge)
        else:
            unresolved.append(call_resolver.unresolved(call, relative_path=relative_path))


def _line_count(text: str) -> int:
    return text.count("\n") + 1 if text else 0


def _dedupe_nodes(nodes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[str] = set()
    result: list[dict[str, Any]] = []
    for node in nodes:
        node_id = str(node.get("id") or "")
        if not node_id or node_id in seen:
            continue
        seen.add(node_id)
        result.append(node)
    return result


def _dedupe_edges(edges: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[tuple[str, str, str]] = set()
    result: list[dict[str, Any]] = []
    for edge in edges:
        key = (str(edge.get("source") or ""), str(edge.get("target") or ""), str(edge.get("kind") or ""))
        if not all(key) or key in seen:
            continue
        seen.add(key)
        result.append(edge)
    return result
