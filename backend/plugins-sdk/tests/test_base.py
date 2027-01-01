"""An author can write and exercise a plugin with the SDK and the standard library alone."""

import subprocess
import sys
from pathlib import Path
from typing import Any
from unittest import IsolatedAsyncioTestCase, TestCase

import octryx_plugins
from octryx_plugins.base import BasePlugin, ChannelPlugin, PluginMetadata, PluginToolDefinition

SOURCE = Path(octryx_plugins.__file__).resolve().parents[1]
ISOLATED_IMPORT = """
import sys
sys.path.insert(0, sys.argv[1])
before = set(sys.modules)
import octryx_plugins.base
loaded = {name.partition(".")[0] for name in set(sys.modules) - before}
print(sorted(loaded - set(sys.stdlib_module_names) - {"octryx_plugins"}))
"""


class EchoPlugin(BasePlugin):
    metadata = PluginMetadata(id="echo", name="Echo", version="1.0.0", description="Returns its input")

    async def execute(self, params: dict, context: Any) -> dict[str, Any]:
        return {"echo": params["text"], "context": context}

    def get_tools(self) -> list[PluginToolDefinition]:
        return [PluginToolDefinition("echo_text", "Return the text", {"type": "object"}, risk="read")]


class MemoryChannel(ChannelPlugin):
    async def initialize(self) -> None:
        self._initialized = True
        self.messages: list[dict[str, Any]] = []

    async def shutdown(self) -> None:
        self._initialized = False

    async def send_message(self, target: str, content: str, **kwargs) -> bool:
        self.messages.append({"target": target, "content": content, **kwargs})
        return True

    async def receive_message(self) -> dict[str, Any] | None:
        return self.messages.pop(0) if self.messages else None

    def get_plugin_info(self) -> dict[str, Any]:
        return {"id": self.plugin_id, "name": "Memory", "config_fields": []}


class ContractTests(TestCase):
    def test_import_needs_only_the_standard_library(self):
        # -S leaves out site-packages, so an undeclared dependency fails to import here.
        done = subprocess.run(
            [sys.executable, "-I", "-S", "-c", ISOLATED_IMPORT, str(SOURCE)],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout.strip(), "[]")

    def test_metadata_defaults_are_not_shared(self):
        first = PluginMetadata("a", "A", "1", "")
        second = PluginMetadata("b", "B", "1", "")
        first.tags.append("x")
        first.dependencies.append("y")
        self.assertEqual((second.author, second.tags, second.dependencies), ("", [], []))

    def test_a_tool_declares_no_risk_or_access_by_default(self):
        tool = PluginToolDefinition("t", "T", {})
        self.assertEqual((tool.risk, tool.scopes, tool.required_config), (None, (), None))
        self.assertEqual((tool.mutates_state, tool.audit_required), (None, None))
        self.assertEqual((tool.filesystem_access, tool.network_access), ("none", "none"))

    def test_incomplete_plugins_cannot_be_created(self):
        class Incomplete(BasePlugin):
            def get_tools(self):
                return []

        class IncompleteChannel(ChannelPlugin):
            async def initialize(self):
                return None

        with self.assertRaises(TypeError):
            Incomplete()
        with self.assertRaises(TypeError):
            IncompleteChannel("memory", {})


class AuthorTests(IsolatedAsyncioTestCase):
    async def test_minimal_plugin(self):
        plugin = EchoPlugin()
        self.assertIsNone(plugin.on_load())
        self.assertEqual([tool.name for tool in plugin.get_tools()], ["echo_text"])
        self.assertEqual(await plugin.execute({"text": "hi"}, "ctx"), {"echo": "hi", "context": "ctx"})
        self.assertIsNone(plugin.on_unload())

    async def test_minimal_channel(self):
        channel = MemoryChannel("memory", {"enabled": True})
        await channel.initialize()
        self.assertTrue(await channel.send_message("room", "hello", thread="1"))
        self.assertEqual(await channel.receive_message(), {"target": "room", "content": "hello", "thread": "1"})
        self.assertIsNone(await channel.receive_message())
        await channel.shutdown()

    def test_channel_state_comes_from_its_configuration(self):
        channel = MemoryChannel("memory", {})
        self.assertFalse(channel.INBOUND_POLLING)
        self.assertFalse(channel.is_enabled())
        self.assertTrue(channel.inbound_enabled)
        channel.set_enabled(True)
        self.assertTrue(channel.is_enabled())
        self.assertFalse(MemoryChannel("memory", {"__inbound": False}).inbound_enabled)
