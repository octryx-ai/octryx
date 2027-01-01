"""The configuration packages sit below the services that use them: nothing they load leads back to them."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[3]
SPLIT_PACKAGES = {"app.services", "app.api", "app.web", "app.agent"}
CONFIG_PACKAGES = ("app.services.config_contracts", "app.services.config_store", "app.services.system_config")
FORMER_TARGETS = {f"app.services.{name}" for name in ("flows", "model_selection", "office", "session", "worker")}


def _package(module: str) -> str:
    parts = module.split(".")
    return ".".join(parts[:3 if ".".join(parts[:2]) in SPLIT_PACKAGES else 2])


def _exists(module: str) -> bool:
    path = BACKEND.joinpath(*module.split("."))
    return path.is_dir() or path.with_suffix(".py").is_file()


def _files(package: str) -> list[Path]:
    path = BACKEND.joinpath(*package.split("."))
    if package == "app" or package in SPLIT_PACKAGES:
        return [path / "__init__.py"]
    return sorted(path.rglob("*.py")) if path.is_dir() else [path.with_suffix(".py")]


def _imports(file: Path) -> set[str]:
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


def _direct(package: str) -> set[str]:
    targets = {_package(name) for file in _files(package) for name in _imports(file)}
    return {target for target in targets if target != package and _exists(target)}


def _reachable(package: str) -> set[str]:
    seen: set[str] = set()
    pending = [package]
    while pending:
        fresh = _direct(pending.pop()) - seen
        seen |= fresh
        pending.extend(fresh)
    return seen


@pytest.mark.parametrize("package", CONFIG_PACKAGES)
def test_no_import_path_leads_back_to_a_configuration_package(package):
    reachable = _reachable(package)

    assert package not in reachable
    assert not reachable & FORMER_TARGETS


def test_the_contracts_load_no_other_app_package():
    assert _direct("app.services.config_contracts") == set()


def test_the_store_loads_only_the_models_and_the_contracts():
    assert _direct("app.services.config_store") == {"app.models", "app.services.config_contracts"}
