"""The Python adapter of the code map: stdlib ast parsing, Python import rules, FastAPI routes and pytest/unittest
tests. Every Python convention of the map lives in this package."""

from __future__ import annotations

from pathlib import Path, PurePosixPath
from typing import Any

from ..adapter import LinkContext
from . import coverage, frontend
from .link import IMPORT_FIELDS, link

TEST_DIRS = frozenset({"tests", "test"})
CONFTEST = "conftest.py"


def _test_module(path: str) -> bool:
    name = PurePosixPath(path).name
    return name.startswith("test_") or name.endswith("_test.py")


class PythonAdapter:
    name = "python"
    version = 2
    language = "python"

    def matches(self, path: str) -> bool:
        return path.endswith(".py")

    def is_test(self, path: str) -> bool:
        parts = PurePosixPath(path).parts
        return _test_module(path) or parts[-1] == CONFTEST or bool(TEST_DIRS.intersection(parts[:-1]))

    def parse(self, path: str, source: bytes) -> dict[str, Any]:
        return frontend.parse_file(path, source, test_tree=self.is_test(path), test_module=_test_module(path))

    def restore(self, path: str, facts: dict[str, Any], symbols: list[dict[str, Any]],
                imports: list[dict[str, Any]]) -> dict[str, Any]:
        return {"parse": "ok", "symbols": symbols, "facts": facts,
                "imports": [{key: record[key] for key in IMPORT_FIELDS} for record in imports]}

    def link(self, parsed: dict[str, dict[str, Any]], context: LinkContext) -> dict[str, list[dict[str, Any]]]:
        return link(parsed, context.root_name, self.is_test)

    def coverage_edges(self, report: dict[str, Any], root: Path, symbols: list[dict[str, Any]],
                       test_paths: set[str]) -> list[dict[str, Any]]:
        return coverage.coverage_edges(report, root, symbols, test_paths)


ADAPTER = PythonAdapter()

__all__ = ["ADAPTER", "PythonAdapter"]
