"""Validate actual installed contributions, including a fresh process with no bundled packages."""

import os
from pathlib import Path

from app.connector_registry import providers
from app.services.connector_test_service import CONNECTOR_TESTS
from app.services.knowledge.sources.sync.kinds import KINDS
from app.services.mcp_connector_tools import CONNECTOR_MCP_TOOLS
from app.services.named_connections.descriptors import DESCRIPTORS
from app.services.secure_work.intake.registry import source_types
from app.services.tool_config.presets import TOOL_CONFIG_PRESETS
from app.tool_contracts.metadata import get_tool_definition_metadata
from app.tools.registry import TOOL_REGISTRY
from tests.fresh_interpreter_support import run_python_probe


def test_contributions_are_addressable_and_declared():
    packs = providers()
    for field, registry in (("descriptor", DESCRIPTORS), ("connection_test", CONNECTOR_TESTS),
                            ("preset", TOOL_CONFIG_PRESETS)):
        assert {key for key, pack in packs.items() if getattr(pack, field)} == set(registry)
    assert {key for key, pack in packs.items() if pack.knowledge or pack.extension("knowledge.source")} == set(KINDS)
    assert {key for key, pack in packs.items() if pack.work} <= set(source_types())
    assert {name for pack in packs.values() for name in pack.mcp} == set(CONNECTOR_MCP_TOOLS)
    for pack in packs.values():
        assert all(name in TOOL_REGISTRY for _, name, _ in pack.tools)
        assert all(get_tool_definition_metadata(name).risk == "read" for name in pack.mcp)


def test_core_starts_without_native_providers(tmp_path):
    result = run_python_probe("""
import app.connector_registry as registry
registry.PACKS = "absent"
registry.entry_points = lambda **kwargs: ()
registry.providers.cache_clear()
import sys
import app.connector_packs as host
host.__path__ = []
import app.main
from app.services.workflow_runs.platform.catalog import ACTIONS
from app.tool_definitions import get_all_definitions
from app.services.connector_test_service import CONNECTOR_TESTS
from app.services.knowledge.sources.sync.kinds import KINDS
from app.services.mcp_connector_tools import CONNECTOR_MCP_TOOLS
from app.services.mcp_governed_dispatch import GOVERNED_MCP_TOOLS
from app.services.named_connections.descriptors import DESCRIPTORS
from app.services.tool_config.presets import TOOL_CONFIG_PRESETS
from app.tools.registry import TOOL_REGISTRY
assert not any((CONNECTOR_TESTS, KINDS, DESCRIPTORS, CONNECTOR_MCP_TOOLS, TOOL_CONFIG_PRESETS))
assert "jira_release_status" not in GOVERNED_MCP_TOOLS
assert "get_jira_ticket" not in TOOL_REGISTRY
assert "knowledge_search" in TOOL_REGISTRY
assert set(TOOL_REGISTRY) == set(get_all_definitions())
assert "run_kubectl" not in TOOL_REGISTRY
assert not any(key.startswith("jira.") for key in ACTIONS)
from app.tool_contracts.catalog import BUILT_IN_TOOL_NAMES
from app.tools.visibility import connector_activation_decision
from app.services.outbound_egress.private_hosts import installed_connections
import json
schema = app.main.app.openapi()
assert BUILT_IN_TOOL_NAMES == set(TOOL_REGISTRY)
from app.services.flows.trigger_webhooks import read_call
assert read_call("jira_change", {"key": "A-1"}, {}) is None
assert read_call("ci_build", {}, {}) is None
from app.services.secure_work.serializers import serialize_transition_preview
from app.tool_contracts.tool_names import ToolName
from app.tool_contracts.evidence_envelope import TOOL_FAMILY
from app.tool_contracts.connector_labels import CONNECTOR_LABELS
preview = serialize_transition_preview({
    "jira_sync_preview": {"will_mutate_jira": False},
    "conflict": {"source_jira_updated_at": "2026-01-01"},
})
assert preview["source_sync_preview"]["will_mutate_source"] is False
assert preview["conflict"]["source_updated_at"] == "2026-01-01"
advertised = json.dumps([
    schema, get_all_definitions(), preview, list(ToolName), TOOL_FAMILY, CONNECTOR_LABELS
]).lower()
paths = schema["paths"]
for key in ("jira", "servicenow", "confluence"):
    assert key not in advertised, key
    assert key not in installed_connections()
    assert not connector_activation_decision(key, {"enabled_connectors": [key]})[0]
    assert not any(key in path.lower() for path in paths)
    assert not any(key in name for name in sys.modules if name.startswith("app."))
    assert not any(key in name for name in TOOL_REGISTRY)
""", cwd=Path(__file__).resolve().parents[3],
                              env={**os.environ, "DATABASE_URL": f"sqlite+aiosqlite:///{tmp_path}/none.db"})
    assert result.returncode == 0, result.stderr


def test_pack_tools_never_inherit_builtin_visibility():
    from app.tools.visibility import tool_visibility_decision

    for provider in providers().values():
        for _, tool, _ in provider.tools:
            metadata = get_tool_definition_metadata(tool)
            assert metadata.owner_type == "connector", tool
            assert metadata.audit_required, tool
            assert not tool_visibility_decision(tool, {}).visible, tool


def test_incomplete_provider_is_not_partially_registered(monkeypatch):
    import pytest
    from octryx_connectors.provider import Provider

    from app import connector_registry as registry

    spec = Provider("example", "Example", tools=((123, "sample_read", "example.missing:Read"),))
    monkeypatch.setattr(registry, "providers", lambda: {"example": spec})
    with pytest.raises(ValueError, match="Missing implementation"):
        registry.classes()
