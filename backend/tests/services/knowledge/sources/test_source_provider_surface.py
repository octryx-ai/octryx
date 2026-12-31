"""What the Knowledge API offers follows the installed source providers: kinds, fields, routes, tools and links."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from app.api.routes.knowledge._knowledge_connector_http import connector_config_body
from app.services.knowledge.ledger.errors import InvalidEvidenceRequestError
from app.services.knowledge.sources.sync.config import validate_config
from app.services.knowledge.sources.sync.kinds import KINDS
from app.services.knowledge.sources.sync.scope_errors import InvalidPageTreeError
from tests.fresh_interpreter_support import run_python_probe

BACKEND = Path(__file__).resolve().parents[4]
SHARED = {"kind", "connection_id", "schedule_enabled", "schedule_interval_minutes", "products", "version",
          "max_items_per_run", "state"}

_PROBE = """
import app.connector_registry as registry
INSTALLED = {installed!r}
candidates = registry._candidates
registry._candidates = lambda: (row for row in candidates() if row[0] in INSTALLED)
registry.providers.cache_clear()

import asyncio
from types import SimpleNamespace

from fastapi import FastAPI

from app.api.routes.knowledge import knowledge_connection_repositories, knowledge_source_connectors
from app.api.routes.knowledge import knowledge_source_settings, mcp_knowledge
from app.api.routes.knowledge._knowledge_connector_http import ConnectorConfigBody, submitted_config
from app.services.knowledge.ledger.errors import InvalidEvidenceRequestError
from app.services.knowledge.sources.sync.config import validate_config
from app.services.knowledge.sources.sync.contract import ConnectorError
from app.services.knowledge.sources.sync.kinds import KINDS

application = FastAPI()
for module in (knowledge_source_connectors, knowledge_source_settings, knowledge_connection_repositories,
               mcp_knowledge):
    application.include_router(module.router)
schema = application.openapi()
paths = set(schema["paths"])
body = schema["components"]["schemas"]["ConnectorConfigBody"]
tools = mcp_knowledge.SUPPORTED_KNOWLEDGE_MCP_TOOLS


def has(suffix):
    return any(path.endswith(suffix) for path in paths)


def refused(call, error):
    try:
        call()
    except error:
        return True
    return False

"""


def _run(tmp_path, installed: tuple[str, ...], checks: str) -> None:
    result = run_python_probe(_PROBE.format(installed=installed) + checks, cwd=BACKEND,
                              env={**os.environ, "DATABASE_URL": f"sqlite+aiosqlite:///{tmp_path}/none.db"})
    assert result.returncode == 0, result.stderr


def test_each_field_is_offered_only_with_its_provider() -> None:
    full = set(connector_config_body(KINDS).model_fields)
    assert full == SHARED.union(*(entry.fields for entry in KINDS.values()))
    for key, entry in KINDS.items():
        without = {name: other for name, other in KINDS.items() if name != key}
        assert set(connector_config_body(without).model_fields) == full - entry.fields.keys()
        assert set(connector_config_body({key: entry}).model_fields) == SHARED | entry.fields.keys()


def test_every_kind_declares_how_it_is_validated_resolved_and_confined() -> None:
    for key, entry in KINDS.items():
        assert entry.kind == key
        assert (entry.configure is None) != (entry.validate is None), key
        assert (entry.connect is None) != (entry.resolve is None), key
        assert entry.within is not None, key
        assert entry.pinnable == (entry.items is not None), key
        assert (entry.build_multi is None) == (entry.narrow is None), key


def test_a_field_of_an_absent_provider_is_refused_like_any_unknown_field(monkeypatch) -> None:
    jira = {"connector_key": "ops", "kind": "jira", "project_keys": ["OPS"]}
    with pytest.raises(InvalidPageTreeError):
        validate_config(**jira, page_trees=[{"space_key": "ENG", "root_page_id": "1"}])
    monkeypatch.delitem(KINDS, "confluence")
    with pytest.raises(InvalidEvidenceRequestError):
        validate_config(**jira, page_trees=[{"space_key": "ENG", "root_page_id": "1"}])
    with pytest.raises(InvalidEvidenceRequestError):
        validate_config(**jira, made_up="value")
    assert validate_config(**jira, page_trees=None).scope["project_keys"] == ["OPS"]


def test_without_any_provider_nothing_is_offered_or_accepted(tmp_path) -> None:
    _run(tmp_path, (), """
assert KINDS == {}
assert not any(has(suffix) for suffix in (
    "/sample", "/access-mode", "/git-token", "/_git-connection-candidates", "/rest-sources", "/repositories"))
assert not any("/knowledge/connections" in path for path in paths)
assert has("/knowledge/connectors") and has("/runs/last") and has("/source-acl")
assert "enum" not in body["properties"]["kind"] and "const" not in body["properties"]["kind"]
assert not {"spaces", "jql", "tables", "cluster", "ref", "git_token", "scope", "mapping"} & set(body["properties"])
assert "jira_release_status" not in tools and "knowledge_search" in tools
assert refused(lambda: ConnectorConfigBody(kind="jira"), ValueError)
for kind in ("confluence", "jira", "servicenow", "kubernetes", "git_repository", "custom_rest"):
    assert refused(lambda: validate_config(connector_key="ops", kind=kind), InvalidEvidenceRequestError)
""")


def test_only_the_installed_provider_is_offered(tmp_path) -> None:
    _run(tmp_path, ("jira",), """
assert set(KINDS) == {"jira"}
assert body["properties"]["kind"]["const"] == "jira"
assert {"project_keys", "jql", "releases"} <= set(body["properties"])
assert not {"spaces", "page_trees", "tables", "cluster", "ref", "git_token", "scope"} & set(body["properties"])
assert not has("/sample") and not has("/git-token") and not has("/rest-sources")
assert tools["jira_release_status"]["required_scopes"] == ["knowledge:read"]
sent = ConnectorConfigBody(kind="jira", project_keys=["OPS"], git_token="never-stored")
assert refused(lambda: validate_config(connector_key="ops", **submitted_config(sent)), InvalidEvidenceRequestError)
kept = ConnectorConfigBody(kind="jira", project_keys=["OPS"], connector_key="other")
assert validate_config(connector_key="ops", **submitted_config(kept)).connector_key == "ops"
""")


def test_a_repository_never_reads_through_an_absent_connection_provider(tmp_path) -> None:
    _run(tmp_path, ("git_repository",), """
from app.services.knowledge.sources.sync.git_autolink import git_connection_candidates
from app.services.knowledge.sources.sync.git_bitbucket import linked_git_connection, usable_connection
from app.services.knowledge.sources.sync.git_cloud import git_repository_connection

assert has("/access-mode") and has("/git-token") and has("/_git-connection-candidates")
assert not any("/knowledge/connections" in path for path in paths)


class Stored:
    def __init__(self, tool):
        self.tool = tool

    async def get(self, _model, _key):
        return SimpleNamespace(tool_name=self.tool)  # any further read would fail the probe


def reason(call):
    try:
        asyncio.run(call)
    except ConnectorError as error:
        return error.reason
    return None


for tool, host in (("github", "github.com"), ("bitbucket", "bitbucket.org")):
    scope = {"remote": f"https://{host}/acme/shop", "fetch_mode": "remote_git"}
    assert asyncio.run(git_connection_candidates(None, "p", scope)) == []
    assert reason(linked_git_connection(Stored(tool), "p", scope, "c")) == "connection_not_available"
    assert reason(usable_connection(Stored(tool), "p", "c")) == "connection_not_available"
assert reason(git_repository_connection(None, "p", scope)) == "connection_not_configured"
""")


async def test_a_stored_connector_stays_readable_without_its_provider(db, monkeypatch) -> None:
    from app.models.project.knowledge_source_sync import KnowledgeSourceConnector
    from app.services.knowledge.sources.sync.service_describe import describe_connector
    from tests.knowledge_evidence_seed_support import seed_workspace

    scope = {"project_keys": ["OPS"], "jql": None}
    row = KnowledgeSourceConnector(project_id=await seed_workspace(db), connector_key="ops", kind="jira", scope=scope,
                                   products=[], cursor={})
    db.add(row)
    await db.flush()
    assert "release_sync" in await describe_connector(db, row)

    monkeypatch.delitem(KINDS, "jira")
    described = await describe_connector(db, row)
    assert (described["kind"], described["scope"]) == ("jira", scope)
    assert "release_sync" not in described and row.scope == scope


def test_installed_scope_does_not_require_a_second_static_list(monkeypatch):
    from app.services.knowledge.sources.sync.provider_contract import ConnectorKind, ScopeFields

    name = "notes"
    spec = ConnectorKind(name, build=lambda request: None, fields={"folders": (list[str], None)},
                         configure=lambda fields: ScopeFields({"folders": fields.get("folders")}))
    monkeypatch.setitem(KINDS, name, spec)
    body = connector_config_body({name: spec})(kind=name, folders=["public"])
    config = validate_config(connector_key="notes", kind=body.kind, folders=body.folders)
    assert config.kind == name and config.scope == {"folders": ["public"]}


@pytest.mark.parametrize(("name", "kind"), [("x" * 21, "x" * 21), ("invalid kind", "invalid kind"), ("notes", "other")])
def test_unstorable_or_mismatched_kinds_are_refused_before_configuration(monkeypatch, name, kind):
    from app.services.knowledge.sources.sync.provider_contract import ConnectorKind

    spec = ConnectorKind(kind, build=lambda request: None, configure=lambda fields: pytest.fail("not callable"))
    monkeypatch.setitem(KINDS, name, spec)
    with pytest.raises(ValueError):
        connector_config_body({name: spec})
    with pytest.raises(InvalidEvidenceRequestError):
        validate_config(connector_key="notes", kind=name)
