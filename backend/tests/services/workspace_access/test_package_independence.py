"""The access rules sit below the project package: no import, also none inside a function, leads from them to it."""

from __future__ import annotations

import ast
from functools import cache
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[3]
SPLIT_PACKAGES = {"app.services", "app.api", "app.web", "app.agent"}
RULES = "app.services.workspace_access"
GATES = ("app.services.access_control", "app.services.agent_visibility", "app.services.api_key")


def _package(module: str) -> str:
    parts = module.split(".")
    return ".".join(parts[:3 if ".".join(parts[:2]) in SPLIT_PACKAGES else 2])


def _files(package: str) -> list[Path]:
    path = BACKEND.joinpath(*package.split("."))
    if package == "app" or package in SPLIT_PACKAGES:
        return [path / "__init__.py"]
    if path.is_dir():
        return sorted(path.rglob("*.py"))
    return [path.with_suffix(".py")] if path.with_suffix(".py").is_file() else []


def _imported(file: Path) -> set[str]:
    containing = file.relative_to(BACKEND).parent.parts
    found: set[str] = set()
    for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            anchor = containing[: len(containing) - node.level + 1] if node.level else ()
            base = ".".join([*anchor, *([node.module] if node.module else [])])
            found.update({base, *(f"{base}.{alias.name}" for alias in node.names)})
    return {name for name in found if name.split(".")[0] == "app"}


@cache
def _direct(package: str) -> frozenset[str]:
    targets = {_package(name) for file in _files(package) for name in _imported(file)}
    return frozenset(target for target in targets if target != package and _files(target))


def _reachable(package: str) -> set[str]:
    seen: set[str] = set()
    pending = [package]
    while pending:
        fresh = _direct(pending.pop()) - seen
        seen |= fresh
        pending.extend(fresh)
    return seen


def test_the_rules_read_only_the_models_the_viewer_and_the_policy_mode():
    assert _direct(RULES) == {"app.models", "app.services.data_access", "app.services.policy_mode"}


@pytest.mark.parametrize("package", [RULES, *GATES])
def test_nothing_below_a_gate_leads_to_the_project_package_or_back(package):
    reachable = _reachable(package)

    assert "app.services.project" not in reachable
    assert package not in reachable


@pytest.mark.parametrize("package", GATES)
def test_the_gates_decide_by_the_shared_rules(package):
    assert RULES in _reachable(package)
