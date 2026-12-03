"""The contract between the shared map builder and a language adapter: which files it claims, how it parses one
file, how it links its files into the map's sections. Shared code reads only the fields named here."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol

# What an adapter's link may return; the builder merges each section across adapters.
SECTIONS = ("imports", "calls", "routers", "router_includes", "routes", "tests", "test_edges")
# Fields the shared builder reads: a symbol's id, path and line span (coverage, reuse); an import's file (reuse).
SYMBOL_FIELDS = ("id", "path", "line", "end_line")
IMPORT_FILE = "file"


@dataclass(frozen=True)
class LinkContext:
    root_name: str


class Adapter(Protocol):
    name: str
    version: int
    language: str

    def matches(self, path: str) -> bool: ...

    def is_test(self, path: str) -> bool: ...

    # {"parse": state, "symbols": [...], "imports": [...], "facts": {...}}; state "ok" or why the file has no facts.
    def parse(self, path: str, source: bytes) -> dict[str, Any]: ...

    # The parse result again from a previous map: its cached facts plus the file's public symbols and imports.
    def restore(self, path: str, facts: dict[str, Any], symbols: list[dict[str, Any]],
                imports: list[dict[str, Any]]) -> dict[str, Any]: ...

    def link(self, parsed: dict[str, dict[str, Any]], context: LinkContext) -> dict[str, list[dict[str, Any]]]: ...


# Optional hook `coverage_edges(report, root, symbols, test_paths) -> list`: a report in its language's format.
COVERAGE_HOOK = "coverage_edges"


def coverage_hook(adapter: Adapter) -> Callable[..., list[dict[str, Any]]] | None:
    return getattr(adapter, COVERAGE_HOOK, None)


def cache_key(adapter: Adapter) -> str:
    return f"{adapter.name}@{adapter.version}"


__all__ = ["COVERAGE_HOOK", "IMPORT_FILE", "SECTIONS", "SYMBOL_FIELDS", "Adapter", "LinkContext", "cache_key",
           "coverage_hook"]
