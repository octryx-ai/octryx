"""Jira's query, field and discovery helpers belong to the Jira adapter; generic Work code never imports them."""

from __future__ import annotations

import ast
from importlib.util import find_spec, resolve_name
from pathlib import Path

import pytest

import app
from app.services.secure_work import sync_window, work_item_values

APP_ROOT = Path(app.__file__).parent
WORK = "app.services.secure_work"
ADAPTER = f"{WORK}.jira"
HELPERS = {f"{ADAPTER}.{name}" for name in ("jira_discovery", "jira_values", "jira_window")}
RETIRED = (f"{WORK}.jira_values", f"{WORK}.intake.jira_discovery")


def _imported_names(path: Path) -> set[str]:
    package = ".".join(("app", *path.relative_to(APP_ROOT).parent.parts))
    names: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = resolve_name("." * node.level + (node.module or ""), package)
            names.add(base)
            names.update(f"{base}.{alias.name}" for alias in node.names)
    return names


@pytest.mark.parametrize("module", sorted(HELPERS))
def test_the_adapter_owns_its_helpers(module: str) -> None:
    assert find_spec(module) is not None


@pytest.mark.parametrize("module", RETIRED)
def test_the_generic_locations_are_gone(module: str) -> None:
    assert find_spec(module) is None


def test_generic_code_does_not_import_jira_helpers() -> None:
    adapter = APP_ROOT / "services" / "secure_work" / "jira"
    forbidden = HELPERS | set(RETIRED)
    offenders = {
        str(path.relative_to(APP_ROOT)): sorted(found)
        for path in APP_ROOT.rglob("*.py")
        if not path.is_relative_to(adapter) and (found := _imported_names(path) & forbidden)
    }
    assert offenders == {}


def test_the_sync_window_builds_no_provider_query() -> None:
    path = Path(sync_window.__file__)
    assert not hasattr(sync_window, "incremental_jql")
    assert not any(name.startswith(ADAPTER) for name in _imported_names(path))


def test_generic_values_are_imported_from_their_owner() -> None:
    generic = {name for name, value in vars(work_item_values).items()
               if getattr(value, "__module__", None) == work_item_values.__name__}
    offenders = {
        str(path.relative_to(APP_ROOT)): sorted(found)
        for path in (APP_ROOT / "services" / "secure_work").rglob("*.py")
        if (found := _imported_names(path) & {f"{ADAPTER}.jira_values.{name}" for name in generic}
            | _imported_names(path) & {f"{WORK}.jira_values.{name}" for name in generic})
    }
    assert offenders == {}
