"""SDK tools that leave a governance flag undeclared get the default of their risk; declared booleans are kept."""

import pytest
from octryx_plugins.base import BasePlugin, PluginMetadata, PluginToolDefinition

from app.plugins.core import manager
from app.tool_definitions import clear_plugin_tool_metadata, get_tool_definition_metadata
from app.tools.context import ToolContext
from app.tools.registry import execute_tool_with_plugins

TOOL = "sdk_risk_tool"
RISK_DEFAULTS = [("read", False), ("write", True), ("admin", True)]


class RiskPlugin(BasePlugin):
    metadata = PluginMetadata(id="sdk_risk", name="Risk", version="1.0.0", description="Risk")

    def __init__(self, risk, **flags):
        self.tool = PluginToolDefinition(TOOL, "Risk tool", {"type": "object"}, risk=risk, **flags)
        self.calls = []

    def get_tools(self):
        return [self.tool]

    async def execute(self, params, context):
        self.calls.append(params)
        return {"success": True}


@pytest.fixture
def install(monkeypatch):
    def _install(risk, **flags):
        plugin = RiskPlugin(risk, **flags)
        monkeypatch.setattr(manager, "PLUGIN_INSTANCES", {"sdk_risk": plugin})
        return plugin

    yield _install
    clear_plugin_tool_metadata()


def _registered():
    # What the model-facing definition says and what the policies read must be the same.
    offered = manager.get_plugin_tools()[0]["metadata"]
    stored = get_tool_definition_metadata(TOOL)
    assert (offered["mutates_state"], offered["audit_required"]) == (stored.mutates_state, stored.audit_required)
    return stored


async def _execute(project_config=None):
    context = ToolContext(user_id="u1", project_ids=[], roles=["admin"], session_id="s1",
                          project_config=project_config or {}, db=None, workspace_root="/tmp")
    return await execute_tool_with_plugins(TOOL, {"value": "x"}, context)


@pytest.mark.parametrize(("risk", "default"), RISK_DEFAULTS)
def test_undeclared_flags_take_the_risk_default(install, risk, default):
    install(risk)

    metadata = _registered()

    assert metadata.mutates_state is default
    assert metadata.audit_required is default
    assert metadata.approval_required is default


@pytest.mark.parametrize("declared", [True, False])
@pytest.mark.parametrize(("risk", "default"), RISK_DEFAULTS)
def test_declared_booleans_override_the_default_independently(install, risk, default, declared):
    install(risk, mutates_state=declared)
    metadata = _registered()
    assert (metadata.mutates_state, metadata.audit_required) == (declared, default)

    install(risk, audit_required=declared)
    metadata = _registered()
    assert (metadata.mutates_state, metadata.audit_required) == (default, declared)
    # Neither flag can lower what the risk itself requires.
    assert metadata.approval_required is default


async def test_read_tool_runs_through_the_registry(install):
    plugin = install("read")

    assert await _execute() == {"success": True}
    assert plugin.calls == [{"value": "x"}]


@pytest.mark.parametrize(("config", "category"), [
    ({"approval_policy": {"require_for_risks": ["write", "admin"]}}, "approval_required"),
    ({"tool_policy": {"denylist": [TOOL]}}, "denied_by_policy"),
])
@pytest.mark.parametrize("flags", [{}, {"mutates_state": False, "audit_required": False}])
@pytest.mark.parametrize("risk", ["write", "admin"])
async def test_declared_flags_never_bypass_approval_or_policy(install, risk, flags, config, category):
    plugin = install(risk, **flags)

    result = await _execute(config)

    assert result["tool_execution"]["category"] == category
    assert plugin.calls == []
