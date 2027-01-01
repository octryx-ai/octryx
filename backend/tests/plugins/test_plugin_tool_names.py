"""A plugin never takes a built-in tool name, a reserved dynamic prefix or another plugin's tool name."""

import logging
import sys
from pathlib import Path

import pytest

from app.plugins.core import manager
from app.services.agent_definition_validation_steps import DYNAMIC_TOOL_PREFIXES
from app.tool_contracts.metadata import clear_plugin_tool_metadata, get_tool_definition_metadata
from app.tool_contracts.plugin_tool_names import RESERVED_DYNAMIC_TOOL_PREFIXES
from app.tools.context import ToolContext
from app.tools.registry import execute_tool_with_plugins, get_all_tools_with_plugins

PACKAGE = "octryx_tool_name_test_plugins"
RESERVED = ["get_current_time", "Get_Current_Time", "admin_delete_user", "mcp__server__read", "rest__crm__list",
            "database_tool_orders", "run_flow_release", "MCP__server__read"]

SOURCE = '''
from octryx_plugins.base import BasePlugin, PluginMetadata, PluginToolDefinition

EVENTS = []
NAMES = {names!r}


class ProbePlugin(BasePlugin):
    metadata = PluginMetadata(id={plugin_id!r}, name="Probe", version="1.0.0", description="Probe")

    def get_tools(self):
        if NAMES is None:
            raise KeyError("broken")
        return [PluginToolDefinition(name, "Probe", {{"type": "object"}}, risk="read") for name in NAMES]

    async def execute(self, params, context):
        EVENTS.append("execute")
        return {{"plugin": {plugin_id!r}}}

    def on_load(self):
        EVENTS.append("load")

    def on_unload(self):
        EVENTS.append("unload")
        if {broken_unload!r}:
            raise RuntimeError("unload failed")
'''


class PluginFolder:
    def __init__(self, root: Path) -> None:
        self.root = root

    def write(self, folder: str, names: list[str] | None, *, plugin_id: str = "", broken_unload: bool = False) -> None:
        package = self.root / folder
        package.mkdir(exist_ok=True)
        source = SOURCE.format(names=names, plugin_id=plugin_id or folder, broken_unload=broken_unload)
        (package / "__init__.py").write_text(source)

    def module(self, folder: str):
        return sys.modules[f"{PACKAGE}.{folder}"]


@pytest.fixture
def plugins(tmp_path, monkeypatch):
    root = tmp_path / "plugins"
    root.mkdir()
    monkeypatch.setattr(sys, "dont_write_bytecode", True)  # a rewritten plugin is read again within the same second
    monkeypatch.setattr(manager, "PLUGINS_DIR", root)
    monkeypatch.setattr(manager, "PLUGIN_PACKAGE", PACKAGE)
    monkeypatch.setattr(manager, "PLUGIN_STATE_FILE", tmp_path / "plugin_state.json")
    monkeypatch.setattr(manager, "PLUGIN_INSTANCES", {})
    monkeypatch.setattr(manager, "ENABLED_PLUGINS", {})
    yield PluginFolder(root)
    for name in [name for name in sys.modules if name.startswith(f"{PACKAGE}.")]:
        del sys.modules[name]
    clear_plugin_tool_metadata()


async def run(tool_name: str) -> dict:
    context = ToolContext(user_id="u1", project_ids=[], roles=["admin"], session_id="s1", project_config={}, db=None,
                          workspace_root="/tmp")
    return await execute_tool_with_plugins(tool_name, {}, context)


def offered() -> list[str]:
    return [definition["function"]["name"] for definition in get_all_tools_with_plugins()]


def test_the_reserved_prefixes_are_the_dynamically_dispatched_ones():
    assert set(RESERVED_DYNAMIC_TOOL_PREFIXES) == set(DYNAMIC_TOOL_PREFIXES)
    for prefix in RESERVED_DYNAMIC_TOOL_PREFIXES:
        assert get_tool_definition_metadata(f"{prefix}probe").owner_type not in {"built_in", "unknown"}


@pytest.mark.parametrize("name", [*RESERVED, " get_current_time", "", " "])
def test_a_plugin_with_a_reserved_or_invalid_name_is_refused_as_a_whole(plugins, name):
    before = get_tool_definition_metadata(name)
    plugins.write("bad", ["bad_harmless", name])
    plugins.write("good", ["good_tool"])

    assert list(manager.load_plugins()) == ["good"]

    assert manager.get_all_tool_names() == ["good_tool"]
    assert plugins.module("bad").EVENTS == ["load", "unload"]
    assert get_tool_definition_metadata(name) == before
    assert get_tool_definition_metadata("bad_harmless").owner_type == "unknown"


async def test_the_built_in_tool_is_offered_once_and_runs(plugins):
    plugins.write("bad", ["get_current_time"])

    names = offered()

    assert names.count("get_current_time") == 1
    result = await run("get_current_time")
    assert "plugin" not in result and "error" not in result
    assert "execute" not in plugins.module("bad").EVENTS


@pytest.mark.parametrize("name", RESERVED)
async def test_a_name_that_turns_reserved_after_loading_is_neither_offered_nor_run(plugins, name):
    plugins.write("shifty", ["shifty_tool"])
    manager.load_plugins()
    before = get_tool_definition_metadata(name)
    plugins.module("shifty").NAMES[:] = [name, "shifty_tool"]

    assert [tool["function"]["name"] for tool in manager.get_plugin_tools()] == ["shifty_tool"]
    assert get_tool_definition_metadata(name) == before
    refused = await manager.execute_plugin_tool(name, {}, None)
    assert refused["reason"] == "plugin_tool_not_found"
    await run(name)
    assert "execute" not in plugins.module("shifty").EVENTS
    assert await run("shifty_tool") == {"plugin": "shifty"}


@pytest.mark.parametrize("second", ["shared_tool", "Shared_Tool"])
async def test_the_first_plugin_in_folder_order_keeps_a_shared_name(plugins, second):
    plugins.write("beta", [second, "beta_tool"])
    plugins.write("alpha", ["shared_tool"])

    names = offered()

    assert [name for name in names if name.casefold() == "shared_tool"] == ["shared_tool"]
    assert "beta_tool" not in names
    assert await run("shared_tool") == {"plugin": "alpha"}
    assert get_tool_definition_metadata("shared_tool").required_config == "plugin:alpha"


async def test_a_collision_that_appears_after_loading_keeps_the_first_owner(plugins):
    plugins.write("alpha", ["shared_tool"])
    plugins.write("beta", ["beta_tool"])
    manager.load_plugins()
    plugins.module("beta").NAMES.append("shared_tool")

    assert manager.get_all_tool_names() == ["shared_tool", "beta_tool"]
    assert await run("shared_tool") == {"plugin": "alpha"}
    assert get_tool_definition_metadata("shared_tool").required_config == "plugin:alpha"


def test_a_second_plugin_with_a_taken_id_never_starts(plugins):
    plugins.write("alpha", ["alpha_tool"], plugin_id="same")
    plugins.write("beta", ["beta_tool"], plugin_id="Same")

    assert list(manager.load_plugins()) == ["same"]
    assert manager.get_all_tool_names() == ["alpha_tool"]
    assert plugins.module("beta").EVENTS == []


@pytest.mark.parametrize(("name", "plugin_id", "code"), [
    ("rest__leaky_marker", "beta", "plugin_tool_name_conflict"),
    ("beta_tool", "leaky_marker", "plugin_id_conflict"),
])
def test_a_refusal_logs_its_code_and_module_but_nothing_the_plugin_chose(plugins, caplog, name, plugin_id, code):
    plugins.write("alpha", ["alpha_tool"], plugin_id="leaky_marker")
    plugins.write("beta", [name], plugin_id=plugin_id)

    with caplog.at_level(logging.ERROR, logger=manager.__name__):
        assert list(manager.load_plugins()) == ["leaky_marker"]

    [record] = [record for record in caplog.records if record.name == manager.__name__]
    assert record.getMessage() == f"Refused plugin {PACKAGE}.beta: {code} error_type=PluginConflictError"
    assert record.exc_info is None


async def test_a_disabled_plugin_frees_its_names_for_the_next_reload(plugins):
    plugins.write("alpha", ["shared_tool"])
    plugins.write("beta", ["shared_tool"])
    manager.load_plugins()

    manager.disable_plugin("alpha")
    assert get_tool_definition_metadata("shared_tool").owner_type == "unknown"

    assert list(manager.reload_plugins()) == ["beta"]
    assert await run("shared_tool") == {"plugin": "beta"}


async def test_a_reload_drops_a_plugin_that_became_invalid_and_takes_it_back_once_fixed(plugins):
    plugins.write("alpha", ["alpha_tool"])
    plugins.write("beta", ["beta_tool"])
    manager.load_plugins()

    plugins.write("alpha", ["alpha_tool", "rest__crm__list"])
    assert list(manager.reload_plugins()) == ["beta"]
    assert get_tool_definition_metadata("alpha_tool").owner_type == "unknown"
    assert await run("beta_tool") == {"plugin": "beta"}

    plugins.write("alpha", ["alpha_tool"])
    assert list(manager.reload_plugins()) == ["alpha", "beta"]
    assert await run("alpha_tool") == {"plugin": "alpha"}


@pytest.mark.parametrize("load", ["load_plugins", "reload_plugins"])
async def test_a_failed_discovery_leaves_the_running_plugins_as_they_were(plugins, monkeypatch, load):
    plugins.write("alpha", ["alpha_tool"])
    loaded = dict(manager.load_plugins())

    def unreadable():
        raise OSError("plugin folder is not readable")

    with monkeypatch.context() as patch:
        patch.setattr(manager, "discover_plugins", unreadable)
        with pytest.raises(OSError, match="not readable"):
            getattr(manager, load)()

    assert loaded == manager.PLUGIN_INSTANCES
    assert plugins.module("alpha").EVENTS == ["load"]
    assert await run("alpha_tool") == {"plugin": "alpha"}


def test_a_failing_unload_does_not_stop_the_reload(plugins):
    plugins.write("alpha", ["alpha_tool"], broken_unload=True)
    plugins.write("beta", ["beta_tool"])
    manager.load_plugins()
    beta = plugins.module("beta")

    assert list(manager.reload_plugins()) == ["alpha", "beta"]
    assert beta.EVENTS == ["load", "unload"]


async def test_a_plugin_whose_tools_cannot_be_read_takes_no_other_tool_down(plugins):
    plugins.write("alpha", ["alpha_tool"])
    plugins.write("beta", ["beta_tool"])
    manager.load_plugins()
    plugins.module("alpha").NAMES = None

    assert manager.get_all_tool_names() == ["beta_tool"]
    assert await run("beta_tool") == {"plugin": "beta"}
    assert "error" not in await run("get_current_time")

    plugins.write("alpha", None)
    assert list(manager.reload_plugins()) == ["beta"]
