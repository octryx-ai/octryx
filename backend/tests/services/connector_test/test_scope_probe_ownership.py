"""Each connector pack owns its probes; descriptors only declare that a listing exists."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

import app.services.named_connections as named_connections
from app.connector_packs.jira import health as jira_health
from app.services.connector_test import scope_check
from app.services.connector_test.visible_scopes import VisibleScopes
from app.services.named_connections.descriptors import DESCRIPTORS
from tests.fresh_interpreter_support import run_python_probe


def test_every_declared_listing_has_exactly_one_probe() -> None:
    declared = {name for name, descriptor in DESCRIPTORS.items() if descriptor.lists_visible_scopes}
    assert declared == {"confluence", "jira", "servicenow"}
    for name in declared:
        assert scope_check.scope_probe(name).__module__ == f"app.connector_packs.{name}.health"
    assert {name for name, item in DESCRIPTORS.items() if item.public()["lists_visible_scopes"]} == declared


def test_named_connections_never_imports_the_connection_test() -> None:
    offenders = []
    for path in Path(named_connections.__file__).parent.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names = []
            if isinstance(node, ast.ImportFrom):
                names = [node.module or "", *(alias.name for alias in node.names)]
            elif isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            if any("connector_test" in name.split(".") for name in names):
                offenders.append(f"{path.name}:{node.lineno}")
    assert offenders == []


def test_the_shared_probe_modules_load_no_pack_probe() -> None:
    result = run_python_probe("""
import sys
import app.services.connector_test.collab
import app.services.connector_test.scope_check
import app.services.connector_test.wrappers
loaded = [name for name in sys.modules if name.startswith("app.connector_packs.") and name.endswith(".health")]
assert not loaded, loaded
""", cwd=Path(__file__).resolve().parents[3])
    assert result.returncode == 0, result.stderr


async def test_the_probe_gets_the_config_and_the_descriptors_configured_keys(monkeypatch) -> None:
    calls = []
    client = object()

    async def probe(config, configured, *, httpx_module):
        calls.append((config, configured, httpx_module))
        return VisibleScopes(keys=("proj1",))

    monkeypatch.setattr(jira_health, "visible_scopes", probe)
    config = {"jira_allowed_projects": ["PROJ1", "PROJ2"]}
    check = await scope_check.check_scopes("jira", config, httpx_module=client)
    assert calls == [(config, frozenset({"PROJ1", "PROJ2"}), client)]
    assert check is not None and check["missing"] == ["PROJ2"]


@pytest.mark.parametrize("connector", ["github", "unknown"])
async def test_a_connector_without_a_listing_is_not_checked(connector: str) -> None:
    assert await scope_check.check_scopes(connector, {}, httpx_module=object()) is None
