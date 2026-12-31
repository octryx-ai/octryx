"""Knowledge source scopes and connections belong to their provider; the host works without any of them."""

import importlib
import os
from pathlib import Path

import pytest

from tests.fresh_interpreter_support import run_python_probe

BACKEND = Path(__file__).resolve().parents[4]


@pytest.mark.parametrize(("provider", "module"), [
    ("confluence", "confluence_scope"),
    ("jira", "jira_release_config"),
    ("servicenow", "servicenow_connection"),
    ("servicenow", "servicenow_scope"),
])
def test_an_installed_provider_owns_its_scope_module(provider, module):
    loaded = importlib.import_module(f"app.services.knowledge.sources.sync.{module}")
    assert f"connector_packs/{provider}/runtime/" in Path(loaded.__file__).as_posix()


def test_generic_source_paths_work_without_any_provider(tmp_path):
    result = run_python_probe("""
import asyncio
import sys
from importlib.util import find_spec
from types import SimpleNamespace

import app.connector_registry as registry
registry.PACKS = "absent"
registry.entry_points = lambda **kwargs: ()
registry.providers.cache_clear()

import app.api.routes.knowledge.knowledge_source_connectors
from app.services.knowledge.ledger.errors import InvalidEvidenceRequestError
from app.services.knowledge.retrieval.hit_origin import _container
from app.services.knowledge.retrieval.issue_keys import issue_keys
from app.services.knowledge.structured.profile import structured_profile
from app.services.knowledge.structured.tickets import ticket_types
from app.services.knowledge.structured.ops_layer import select_operations
from app.services.knowledge.sources.sync.config_fields import BuiltInFields, built_in_scope
from app.services.knowledge.sources.sync.config_within import scope_within_connection
from app.services.knowledge.sources.sync.connections import connection_from_config
from app.services.knowledge.sources.sync.contract import REASON_CONNECTOR_KIND_UNKNOWN, ConnectorError
from app.services.knowledge.sources.sync.scope_connections import resolve_scope_connections, scope_items

OWNED = ("confluence_scope", "jira_release_config", "servicenow_connection", "servicenow_scope")
SCOPE = {"spaces": ["ENG"], "project_keys": ["ENG"], "tables": ["incident"]}

def refused(call):
    try:
        call()
    except ConnectorError as error:
        return error.reason == REASON_CONNECTOR_KIND_UNKNOWN
    return False

for kind in ("confluence", "jira", "servicenow"):
    assert scope_items(kind, SCOPE) == ()
    assert not scope_within_connection(kind, SCOPE, SimpleNamespace(kind=kind, allowed_scopes=None))
    assert refused(lambda: connection_from_config(kind, {}))
    assert refused(lambda: asyncio.run(resolve_scope_connections(None, kind=kind, project_id="p", scope=SCOPE)))
    try:
        built_in_scope(kind, BuiltInFields())
    except InvalidEvidenceRequestError:
        pass
    else:
        raise AssertionError(kind)
assert _container("confluence", "1", SCOPE) is None
assert _container("jira", "ENG-1", SCOPE) is None
assert not issue_keys("ENG-1 INC0000123")
assert "JiraIssue" in ticket_types()  # Historical nodes stay navigable.
assert structured_profile().ops_connector_kinds == ()
assert asyncio.run(select_operations(SimpleNamespace(profile=structured_profile()))) == []
for name in OWNED:
    module = f"app.services.knowledge.sources.sync.{name}"
    assert module not in sys.modules, module
    assert find_spec(module) is None, module
""", cwd=BACKEND, env={**os.environ, "DATABASE_URL": f"sqlite+aiosqlite:///{tmp_path}/none.db"})
    assert result.returncode == 0, result.stderr
