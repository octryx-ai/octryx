"""Coverage edges from a coverage.py JSON report with per-test contexts (`coverage json --show-contexts`): each
covered line maps to the innermost symbol whose span holds it, for the test its context names."""

from __future__ import annotations

from pathlib import Path, PurePosixPath
from typing import Any

CONTEXT_PHASE = "|"
TEST_SEPARATOR = "::"


def _relative(root: Path, name: str) -> str:
    pure = PurePosixPath(name.replace("\\", "/"))
    if pure.is_absolute():
        for base in (root, root.resolve()):
            try:
                return pure.relative_to(base.as_posix()).as_posix()
            except ValueError:
                continue
        return ""
    return pure.as_posix()


def _innermost(symbols: list[dict[str, Any]]) -> dict[int, str]:
    found: dict[int, str] = {}
    for record in sorted(symbols, key=lambda item: (item["line"] - item["end_line"], item["id"])):
        for line in range(record["line"], record["end_line"] + 1):
            found[line] = record["id"]
    return found


def coverage_edges(report: dict[str, Any], root: Path, symbols: list[dict[str, Any]],
                   test_paths: set[str]) -> list[dict[str, Any]]:
    symbols_by_path: dict[str, list[dict[str, Any]]] = {}
    for record in symbols:
        symbols_by_path.setdefault(record["path"], []).append(record)
    files = report.get("files")
    edges: set[tuple[str, str]] = set()
    for name, entry in sorted(files.items()) if isinstance(files, dict) else []:
        path = _relative(root, str(name))
        contexts = entry.get("contexts") if isinstance(entry, dict) else None
        if path not in symbols_by_path or path in test_paths or not isinstance(contexts, dict):
            continue
        lines = _innermost(symbols_by_path[path])
        for line, names in contexts.items():
            symbol = lines.get(int(line)) if str(line).isdigit() else None
            for context in names if symbol and isinstance(names, list) else []:
                test = str(context).split(CONTEXT_PHASE)[0]
                if TEST_SEPARATOR in test:
                    edges.add((test, symbol))
    return [{"test": test, "symbol": symbol, "source": "coverage"} for test, symbol in edges]


__all__ = ["coverage_edges"]
