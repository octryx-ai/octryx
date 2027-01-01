"""Turns extracted calls into graph edges, or into unresolved references when no single target is proven."""

from __future__ import annotations

from typing import Any

from .graph_java_resolution import JavaCallResolver
from .graph_primitives import unresolved_reference
from .graph_python_resolution import PythonCallResolver
from .graph_script_resolution import ScriptCallResolver
from .graph_symbol_table import RepositorySymbols


class CallResolver:
    def __init__(self, *, symbol_by_id: dict[str, dict[str, Any]], file_texts: dict[str, str]) -> None:
        self._symbols = RepositorySymbols(symbol_by_id, file_texts)
        script = ScriptCallResolver(self._symbols)
        self._resolvers = {
            "python": PythonCallResolver(self._symbols),
            "typescript": script,
            "javascript": script,
            "java": JavaCallResolver(self._symbols),
        }

    def edge(self, call: dict[str, Any], *, relative_path: str, language: str) -> dict[str, Any] | None:
        symbol, proven = self._resolvers[language].resolve(call, relative_path)
        if symbol is None:
            return None
        return {
            "source": call["source"],
            "target": symbol["id"],
            "kind": "calls",
            "label": call["target"],
            "confidence": "EXTRACTED" if proven else "INFERRED",
            "metadata": {
                "extractor": call["extractor"],
                "line": call["line"],
                "resolution": "static_reference" if proven else "unique_visible_method",
            },
        }

    def unresolved(self, call: dict[str, Any], *, relative_path: str) -> dict[str, Any]:
        candidates = len(self._symbols.named(call["target"]))
        reason = "ambiguous_call_target" if candidates > 1 else "call_target_not_found"
        if candidates == 1:
            reason = "unproven_call_target"
        return unresolved_reference(relative_path, call["target"], "call", call["line"], reason)


__all__ = ["CallResolver"]
