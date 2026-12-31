"""The host runs plugins written against the SDK contracts, and its own import paths name the same classes."""

import importlib
import json
import sys

import pytest

import app.plugins as host_plugins
from app.plugins.core import base as host_base
from app.plugins.core import manager
from app.tool_definitions import clear_plugin_tool_metadata

CONTRACTS = ("BasePlugin", "ChannelPlugin", "PluginMetadata", "PluginToolDefinition")
TEST_PACKAGE = "octryx_sdk_host_test_plugins"

PLUGIN_SOURCE = '''
from octryx_plugins.base import BasePlugin, PluginMetadata, PluginToolDefinition

EVENTS = []


class EchoPlugin(BasePlugin):
    metadata = PluginMetadata(id="sdk_echo", name="Echo", version="1.0.0", description="Echo", tags=["test"])

    async def execute(self, params, context):
        return {"echo": params["text"]}

    def get_tools(self):
        parameters = {"type": "object", "properties": {"text": {"type": "string"}}}
        return [
            PluginToolDefinition("sdk_echo_text", "Return the text", parameters, risk="read"),
            PluginToolDefinition("sdk_echo_unclassified", "Declares no risk", parameters),
        ]

    def on_load(self):
        EVENTS.append("load")

    def on_unload(self):
        EVENTS.append("unload")
'''


@pytest.fixture
def sdk_contracts():
    return importlib.import_module("octryx_plugins.base")


@pytest.fixture
def installed_plugin(tmp_path, monkeypatch):
    # The real manager on a scratch plugin directory holding one plugin that imports only the SDK.
    package = tmp_path / "plugins" / "sdk_echo"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text(PLUGIN_SOURCE)
    state_file = tmp_path / "plugin_state.json"
    monkeypatch.setattr(manager, "PLUGINS_DIR", package.parent)
    monkeypatch.setattr(manager, "PLUGIN_PACKAGE", TEST_PACKAGE)
    monkeypatch.setattr(manager, "PLUGIN_STATE_FILE", state_file)
    monkeypatch.setattr(manager, "PLUGIN_INSTANCES", {})
    monkeypatch.setattr(manager, "ENABLED_PLUGINS", {})
    yield state_file
    sys.modules.pop(f"{TEST_PACKAGE}.sdk_echo", None)
    clear_plugin_tool_metadata()


@pytest.mark.parametrize("name", CONTRACTS)
def test_host_paths_name_the_sdk_contract(sdk_contracts, name):
    contract = getattr(sdk_contracts, name)
    assert contract.__module__ == "octryx_plugins.base"
    assert getattr(host_base, name) is contract
    assert getattr(host_plugins, name) is contract
    assert name in host_base.__all__


async def test_sdk_plugin_registers_and_executes(installed_plugin):
    loaded = manager.load_plugins()

    assert list(loaded) == ["sdk_echo"]
    assert manager.is_plugin_enabled("sdk_echo")
    assert manager.get_loaded_plugins()[0]["tags"] == ["test"]
    # A tool without a declared risk is never offered.
    assert manager.get_all_tool_names() == ["sdk_echo_text"]
    assert manager.get_plugin_tools()[0]["metadata"]["required_config"] == "plugin:sdk_echo"
    assert await manager.execute_plugin_tool("sdk_echo_text", {"text": "hi"}, None) == {"echo": "hi"}
    refused = await manager.execute_plugin_tool("sdk_echo_unclassified", {"text": "hi"}, None)
    assert refused["reason"] == "plugin_tool_not_found"


async def test_deactivation_unloads_and_survives_a_reload(installed_plugin):
    manager.load_plugins()
    events = sys.modules[f"{TEST_PACKAGE}.sdk_echo"].EVENTS

    assert manager.disable_plugin("sdk_echo")

    assert events == ["load", "unload"]
    assert manager.get_all_tool_names() == []
    result = await manager.execute_plugin_tool("sdk_echo_text", {"text": "hi"}, None)
    assert result["reason"] == "plugin_tool_not_found"
    assert json.loads(installed_plugin.read_text()) == {"sdk_echo": False}

    assert manager.reload_plugins() == {}
    assert manager.is_plugin_discovered("sdk_echo")
    assert manager.get_all_discovered_plugins()[0]["manually_disabled"] is True

    manager.enable_plugin("sdk_echo")
    assert list(manager.reload_plugins()) == ["sdk_echo"]


def test_bundled_channels_implement_the_sdk_contract(sdk_contracts):
    channels = host_plugins._PluginManager()

    assert set(channels.get_known_plugin_ids()) == {"telegram", "email", "msteams", "matrix", "slack"}
    for plugin_id in channels.get_known_plugin_ids():
        channel = channels.load_channel(plugin_id, plugin_id, {"enabled": True})
        assert isinstance(channel, sdk_contracts.ChannelPlugin), plugin_id
        assert channel.is_enabled()
        assert channel.get_plugin_info()["id"] == plugin_id


@pytest.fixture
def memory_channel(sdk_contracts):
    class MemoryChannel(sdk_contracts.ChannelPlugin):
        async def initialize(self):
            self._initialized = True

        async def shutdown(self):
            self._initialized = False

        async def send_message(self, target, content, **kwargs):
            return self._initialized

        async def receive_message(self):
            return None

        def get_plugin_info(self):
            return {"id": self.plugin_id}

    return MemoryChannel


async def test_sdk_channel_runs_through_the_channel_lifecycle(memory_channel):
    channels = host_plugins._PluginManager()
    channels.register_channel_class("memory", memory_channel)

    assert await channels.reload_channel("c1", "memory", {"enabled": True})
    channel = channels.get_channel("c1")
    assert channel.inbound_enabled
    assert await channel.send_message("room", "hello")
    assert channels.get_status("memory") == "running"

    assert await channels.reload_channel("c1", "memory", {"enabled": False})
    assert channels.get_channel("c1") is None
    assert not await channel.send_message("room", "hello")


def test_registration_stays_on_its_manager_and_keeps_the_default_set(memory_channel):
    channels = host_plugins._PluginManager()
    defaults = channels.get_known_plugin_ids()

    channels.register_channel_class("memory", memory_channel)

    assert channels.get_known_plugin_ids() == [*defaults, "memory"]
    assert channels.get_plugin_info("memory") == {"id": "memory"}
    assert host_plugins._PluginManager().get_known_plugin_ids() == defaults


@pytest.mark.parametrize("plugin_id", ["", " memory", "Memory", "a/b", "1memory", "memory\n", "m" * 65, None, 7])
def test_registration_refuses_an_invalid_id(memory_channel, plugin_id):
    channels = host_plugins._PluginManager()
    known = channels.get_known_plugin_ids()

    with pytest.raises(ValueError, match="channel plugin ID"):
        channels.register_channel_class(plugin_id, memory_channel)
    assert channels.get_known_plugin_ids() == known


@pytest.mark.parametrize("plugin_id", ["telegram", "email", "msteams", "matrix", "slack", "memory"])
def test_registration_refuses_a_taken_id(memory_channel, plugin_id):
    channels = host_plugins._PluginManager()
    channels.register_channel_class("memory", memory_channel)
    before = dict(channels._plugin_classes)

    with pytest.raises(ValueError, match="already registered"):
        channels.register_channel_class(plugin_id, memory_channel)
    assert channels._plugin_classes == before


def test_a_bundled_id_stays_reserved_when_its_module_cannot_load(memory_channel, monkeypatch):
    monkeypatch.setitem(sys.modules, "app.plugins.channels.slack_plugin", None)
    channels = host_plugins._PluginManager()
    assert "slack" not in channels.get_known_plugin_ids()

    with pytest.raises(ValueError, match="already registered"):
        channels.register_channel_class("slack", memory_channel)


def test_registration_refuses_what_is_not_a_concrete_channel_class(sdk_contracts, memory_channel):
    class PartialChannel(sdk_contracts.ChannelPlugin):
        async def initialize(self):
            return None

    channels = host_plugins._PluginManager()
    known = channels.get_known_plugin_ids()

    instance = memory_channel("memory", {})
    for candidate in (None, "memory", object, sdk_contracts.BasePlugin, instance):
        with pytest.raises(TypeError, match="ChannelPlugin subclass"):
            channels.register_channel_class("memory", candidate)
    for candidate in (sdk_contracts.ChannelPlugin, PartialChannel):
        with pytest.raises(TypeError, match="abstract"):
            channels.register_channel_class("memory", candidate)
    assert channels.get_known_plugin_ids() == known
