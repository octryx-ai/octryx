"""Outbound egress and connector auth sit below the services that use them: no import path leads back to them."""

from __future__ import annotations

import ast
from functools import cache
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[3]
SPLIT_PACKAGES = frozenset({"app.services", "app.api", "app.web", "app.agent"})
EGRESS = "app.services.outbound_egress"
CONNECTOR_AUTH = "app.services.connector_auth"
URL_USERINFO = "app.services.url_userinfo"


def _package(module: str) -> str:
    parts = module.split(".")
    return ".".join(parts[: 3 if ".".join(parts[:2]) in SPLIT_PACKAGES else 2])


def _files(package: str) -> list[Path]:
    path = BACKEND.joinpath(*package.split("."))
    if package == "app" or package in SPLIT_PACKAGES:
        return [path / "__init__.py"]
    if path.is_dir():
        return sorted(path.rglob("*.py"))
    source = path.with_suffix(".py")
    return [source] if source.is_file() else []


def _imported_names(file: Path) -> set[str]:
    # ``ast.walk`` also sees the imports inside functions: a deferred import is still a dependency.
    containing = file.relative_to(BACKEND).parent.parts
    found: set[str] = set()
    for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            anchor = containing[: len(containing) - node.level + 1] if node.level else ()
            base = ".".join([*anchor, *([node.module] if node.module else [])])
            found.add(base)
            found.update(f"{base}.{alias.name}" for alias in node.names)
    return {name for name in found if name.split(".")[0] == "app"}


@cache
def _direct(package: str) -> frozenset[str]:
    targets = {_package(name) for file in _files(package) for name in _imported_names(file)}
    return frozenset(target for target in targets - {package} if _files(target))


def _path_back(package: str) -> list[str]:
    paths = [[package]]
    seen: set[str] = set()
    while paths:
        path = paths.pop(0)
        for target in sorted(_direct(path[-1])):
            if target == package:
                return [*path, target]
            if target not in seen:
                seen.add(target)
                paths.append([*path, target])
    return []


@pytest.mark.parametrize("package", [EGRESS, CONNECTOR_AUTH, URL_USERINFO])
def test_no_import_path_leads_back(package):
    assert _files(package)
    assert _path_back(package) == []


def test_the_former_back_edges_are_gone():
    assert "app.services.system_config" not in _direct(EGRESS)
    assert "app.services.tool_config" not in _direct(CONNECTOR_AUTH)
    assert CONNECTOR_AUTH not in _direct(EGRESS)


def test_the_userinfo_check_loads_no_other_app_module():
    assert _direct(URL_USERINFO) == frozenset()
