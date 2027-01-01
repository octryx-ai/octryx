"""Exact symbol and module lookups shared by the native Code Graph call resolvers."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from pathlib import PurePosixPath
from typing import Any

TYPE_KINDS = frozenset({"class", "interface", "enum", "record", "annotation"})
FUNCTION_KINDS = frozenset({"function", "async_function", "method"})

Symbol = dict[str, Any]


def single(symbols: Iterable[Symbol]) -> Symbol | None:
    found = list(symbols)
    return found[0] if len(found) == 1 else None


class RepositorySymbols:
    def __init__(self, symbol_by_id: dict[str, Symbol], file_texts: dict[str, str]) -> None:
        self.by_id = symbol_by_id
        self.file_texts = file_texts
        self._qualified: dict[tuple[str, str], list[Symbol]] = defaultdict(list)
        self._labels: dict[str, list[Symbol]] = defaultdict(list)
        for symbol in symbol_by_id.values():
            if symbol["kind"] in TYPE_KINDS | FUNCTION_KINDS:
                self._qualified[(symbol["path"], symbol["qualified_name"])].append(symbol)
                self._labels[symbol["label"]].append(symbol)

    def in_file(self, path: str, qualified_name: str, kinds: frozenset[str] | None = None) -> list[Symbol]:
        found = self._qualified.get((path, qualified_name), [])
        return [symbol for symbol in found if kinds is None or symbol["kind"] in kinds]

    def named(self, label: str) -> list[Symbol]:
        return self._labels.get(label, [])

    def methods_named(self, label: str, language: str) -> list[Symbol]:
        return [
            symbol
            for symbol in self.named(label)
            if symbol["language"] == language
            and symbol["kind"] in FUNCTION_KINDS
            and self.in_file(symbol["path"], symbol["qualified_name"].rpartition(".")[0], TYPE_KINDS)
        ]


class ModuleIndex:
    def __init__(self, paths: Iterable[str], *, suffixes: tuple[str, ...], package_file: str) -> None:
        self._suffixes = suffixes
        self._by_suffix: dict[tuple[str, ...], list[tuple[tuple[str, ...], str]]] = defaultdict(list)
        self._package_dirs: set[tuple[str, ...]] = set()
        for path in paths:
            parts = PurePosixPath(self.strip_suffix(path)).parts
            if not parts or not path.endswith(suffixes):
                continue
            if parts[-1] == package_file:
                parts = parts[:-1]
                self._package_dirs.add(parts)
            for start in range(len(parts)):
                self._by_suffix[parts[start:]].append((parts[:start], path))

    def strip_suffix(self, path: str) -> str:
        return next((path[: -len(suffix)] for suffix in self._suffixes if path.endswith(suffix)), path)

    def exact(self, parts: tuple[str, ...]) -> str:
        found = [path for root, path in self._by_suffix.get(parts, []) if not root]
        return found[0] if len(found) == 1 else ""

    # A source root holding the importing file wins; any other root needs a dotted name or a "src" directory.
    def under_source_root(self, parts: tuple[str, ...], source_path: str, *, skip_packages: bool = False) -> str:
        source_dir = PurePosixPath(source_path).parts[:-1]
        options = [
            (root, path)
            for root, path in self._by_suffix.get(parts, [])
            if not (skip_packages and root in self._package_dirs)
        ]
        enclosing = [path for root, path in options if source_dir[: len(root)] == root]
        found = enclosing or [path for root, path in options if len(parts) > 1 or root[-1] == "src"]
        return found[0] if len(found) == 1 else ""


__all__ = ["FUNCTION_KINDS", "TYPE_KINDS", "ModuleIndex", "RepositorySymbols", "Symbol", "single"]
