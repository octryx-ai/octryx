"""Tests and the symbols they reach: pytest and unittest discovery by their default rules, and static edges from a
test's resolved calls and references, one level through helpers and fixtures of the test tree."""

from __future__ import annotations

import ast
from pathlib import PurePosixPath
from typing import Any

from ..schema import symbol_id

TEST_PREFIX = "test"
CLASS_PREFIX = "Test"
UNITTEST_BASES = frozenset({"TestCase", "IsolatedAsyncioTestCase"})
FIXTURE_DECORATORS = frozenset({"pytest.fixture", "fixture", "pytest_asyncio.fixture"})
CONFTEST = "conftest.py"
RECEIVERS = frozenset({"self", "cls"})


def _parameters(node: ast.AST) -> list[str]:
    arguments = node.args
    names = [item.arg for item in [*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs]]
    return [name for name in names if name not in RECEIVERS]


def _unittest(record: dict[str, Any]) -> bool:
    return any(base.rpartition(".")[2] in UNITTEST_BASES for base in record.get("bases", "").split(", "))


def discover(symbols: list[dict[str, Any]], functions: list[tuple[str, str, ast.AST, bool]]) -> list[dict[str, Any]]:
    classes = {record["qualname"]: record for record in symbols if record["kind"] == "class"}
    found = []
    for qual, own_id, node, top in functions:
        owner = qual.rpartition(".")[0]
        if not node.name.startswith(TEST_PREFIX) or ("." in owner):
            continue
        if top:
            framework = "pytest"
        elif owner in classes and _unittest(classes[owner]):
            framework = "unittest"
        elif owner in classes and owner.startswith(CLASS_PREFIX):
            framework = "pytest"
        else:
            continue
        found.append({"name": qual.replace(".", "::"), "symbol": own_id.partition("#")[2], "framework": framework,
                      "params": _parameters(node) if framework == "pytest" else []})
    return found


def _fixtures(symbols: dict[str, dict[str, Any]]) -> dict[tuple[str, str], str]:
    return {(record["path"], record["name"]): record["id"] for record in symbols.values()
            if record["kind"] == "function" and FIXTURE_DECORATORS.intersection(record["decorators"])
            and "@" not in record["id"]}


def _fixture(fixtures: dict[tuple[str, str], str], path: str, name: str) -> str | None:
    if (path, name) in fixtures:
        return fixtures[(path, name)]
    folder = PurePosixPath(path).parent
    while True:
        conftest = CONFTEST if str(folder) == "." else f"{folder}/{CONFTEST}"
        if (conftest, name) in fixtures:
            return fixtures[(conftest, name)]
        if str(folder) == ".":
            return None
        folder = folder.parent


def static_edges(tests: list[dict[str, Any]], reached: dict[str, set[str]], symbols: dict[str, dict[str, Any]],
                 test_paths: set[str]) -> list[dict[str, Any]]:
    fixtures = _fixtures(symbols)
    direct: set[tuple[str, str]] = set()
    through: dict[tuple[str, str], set[str]] = {}
    for test in tests:
        helpers = {fixture for name in test["params"] if (fixture := _fixture(fixtures, test["file"], name))}
        for target in reached.get(test["symbol"], set()):
            if symbols[target]["path"] in test_paths:
                helpers.add(target)
            else:
                direct.add((test["id"], target))
        for helper in helpers:
            for target in reached.get(helper, set()):
                if symbols[target]["path"] not in test_paths:
                    through.setdefault((test["id"], target), set()).add(helper)
    return [{"test": test, "symbol": target, "source": "static",
             **({"through": sorted(through[(test, target)])} if (test, target) not in direct else {})}
            for test, target in direct | set(through)]


def records_for(path: str, discovered: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{"id": f"{path}::{item['name']}", "file": path, "symbol": symbol_id(path, item["symbol"]),
             "framework": item["framework"], "params": item["params"]} for item in discovered]


__all__ = ["discover", "records_for", "static_edges"]
