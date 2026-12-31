"""Plugin manager - discovers, loads, and manages plugins."""

import importlib.util
import logging
import sys
from pathlib import Path
from typing import Any

from octryx_plugins import BasePlugin

from app.services.error_facts import error_text
from app.tool_contracts.metadata import clear_plugin_tool_metadata, register_plugin_tool_metadata
from app.tool_contracts.results import safe_tool_error_message

from .module_inspection import dangerous_modules, plugin_classes_in
from .plugin_state import read_plugin_state, write_plugin_state
from .tool_claims import (
    PluginConflictError,
    PluginTool,
    claimed_tools,
    normalized_plugin_id,
    offered_definition,
    require_free_plugin_id,
    require_free_tool_names,
)

log = logging.getLogger(__name__)

PLUGINS_DIR = Path(__file__).resolve().parents[1]
PLUGIN_PACKAGE = "app.plugins"
PLUGIN_STATE_FILE = PLUGINS_DIR / "plugin_state.json"

ENABLED_PLUGINS: dict[str, bool] = {}
PLUGIN_INSTANCES: dict[str, BasePlugin] = {}


def discover_plugins() -> list[type[BasePlugin]]:
    plugins = []

    for path in sorted(PLUGINS_DIR.iterdir()):  # load order decides who keeps a name two plugins want
        if path.name.startswith("_") or path.name.startswith("."):
            continue
        if path.is_dir():
            plugin_file = path / "__init__.py"
            if plugin_file.exists():
                module_name = f"{PLUGIN_PACKAGE}.{path.name}"
                plugins.extend(_load_plugin_module(module_name, plugin_file))

        elif path.suffix == ".py" and path.stem != "__init__":
            module_name = f"{PLUGIN_PACKAGE}.{path.stem}"
            try:
                plugins.extend(plugin_classes_in(importlib.import_module(module_name)))
            except Exception as e:
                log.error("Failed to load plugin module %s: %s", path, error_text("plugin_module_load_failed", e))

    return plugins


def _load_plugin_module(module_name: str, file_path: Path) -> list[type[BasePlugin]]:
    # Snapshot sys.modules before loading to detect pollution afterward
    pre_modules = set(sys.modules.keys())
    plugins = []
    try:
        spec = importlib.util.spec_from_file_location(module_name, file_path)
        if spec and spec.loader:
            module = importlib.util.module_from_spec(spec)
            sys.modules[module_name] = module
            spec.loader.exec_module(module)

            # Check for dangerous import pollution
            post_modules = set(sys.modules.keys())
            new_modules = post_modules - pre_modules
            dangerous = dangerous_modules(new_modules)
            if dangerous:
                log.warning(
                    f"Plugin {module_name} imported dangerous modules: {dangerous}. "
                    f"These are ignored but indicate a security concern."
                )

            plugins.extend(plugin_classes_in(module))
    except Exception as e:
        log.error("Failed to load plugin from %s: %s", file_path, error_text("plugin_load_failed", e))
    return plugins


def load_plugins() -> dict[str, BasePlugin]:
    """Load and instantiate all discovered plugins."""
    return _replace_plugins(discover_plugins(), read_plugin_state(PLUGIN_STATE_FILE))


def _replace_plugins(plugin_classes: list[type[BasePlugin]], state: dict[str, bool]) -> dict[str, BasePlugin]:
    global ENABLED_PLUGINS

    loaded: dict[str, BasePlugin] = {}
    for plugin_cls in dict.fromkeys(plugin_classes):
        try:
            instance = plugin_cls()
            plugin_id = instance.metadata.id
            if not state.get(plugin_id, True):
                log.info(f"Plugin {plugin_id} is disabled")
            elif _start_plugin(instance, loaded):
                loaded[plugin_id] = instance
                log.info(f"Loaded plugin: {plugin_id} v{instance.metadata.version}")
        except Exception as e:  # plugin code: one broken plugin must not keep the others from loading
            log.error(
                "Failed to instantiate plugin %s: %s", plugin_cls.__name__, error_text("plugin_instantiate_failed", e)
            )
    ENABLED_PLUGINS = state
    # In place: the package exports this dict.
    PLUGIN_INSTANCES.clear()
    PLUGIN_INSTANCES.update(loaded)
    refresh_plugin_tool_metadata()
    return PLUGIN_INSTANCES


def _start_plugin(plugin: BasePlugin, loaded: dict[str, BasePlugin]) -> bool:
    # False: refused. The conflict's message quotes ids and tool names the plugin chose, so only its code is logged.
    module = type(plugin).__module__
    try:
        require_free_plugin_id(plugin, loaded.values())
    except PluginConflictError as e:
        log.error("Refused plugin %s: %s", module, error_text("plugin_id_conflict", e))
        return False
    plugin.on_load()
    try:
        require_free_tool_names(plugin, loaded.values())  # after on_load, which may set the plugin's tools up
    except PluginConflictError as e:
        _stop_plugin(plugin)
        log.error("Refused plugin %s: %s", module, error_text("plugin_tool_name_conflict", e))
        return False
    except Exception:
        _stop_plugin(plugin)
        raise
    return True


def _stop_plugin(plugin: BasePlugin) -> None:
    try:
        plugin.on_unload()
    except Exception as e:  # plugin code: a failing unload must not keep the plugin, or the others, loaded
        log.error("Failed to unload plugin %s: %s", normalized_plugin_id(plugin), error_text("plugin_unload_failed", e))


def get_plugin_tools() -> list[dict[str, Any]]:
    """Get tool definitions from all loaded plugins."""
    return [offered_definition(tool) for tool in _published_tools()]


def get_all_tool_names() -> list[str]:
    """Get list of all tool names from plugins."""
    return get_model_visible_plugin_tool_names()


def _published_tools() -> list[PluginTool]:
    # The offered tools, whose metadata is what the policies read from now on. Read before the old set is cleared.
    tools = claimed_tools(PLUGIN_INSTANCES.values())
    clear_plugin_tool_metadata()
    for tool in tools:
        register_plugin_tool_metadata(tool.definition.name, tool.metadata)
    return tools


def refresh_plugin_tool_metadata() -> None:
    _published_tools()


def get_model_visible_plugin_tool_names() -> list[str]:
    return [tool.definition.name for tool in _published_tools()]


async def execute_plugin_tool(tool_name: str, params: dict, context: Any) -> dict:
    """Execute a plugin tool by name."""
    for plugin, tool_def, _ in _published_tools():
        if tool_def.name == tool_name:
            plugin_id = normalized_plugin_id(plugin)
            try:
                result = await plugin.execute(params, context)
                return result
            except Exception as e:
                safe_error = safe_tool_error_message(e)
                return {
                    "error": f"Plugin tool execution failed: {safe_error}",
                    "tool_name": tool_name,
                    "plugin_id": plugin_id,
                    "source": "plugin",
                    "error_category": "execution_failed",
                    "reason": "plugin_tool_exception",
                }
    return {
        "error": f"Plugin tool not found: {tool_name}",
        "tool_name": tool_name,
        "source": "plugin",
        "error_category": "invalid_name",
        "reason": "plugin_tool_not_found",
    }


def enable_plugin(plugin_id: str) -> bool:
    """Enable a plugin."""
    global ENABLED_PLUGINS

    ENABLED_PLUGINS[plugin_id] = True
    write_plugin_state(PLUGIN_STATE_FILE, ENABLED_PLUGINS)

    return True


def disable_plugin(plugin_id: str) -> bool:
    """Disable a plugin."""
    global ENABLED_PLUGINS

    if plugin_id in PLUGIN_INSTANCES:
        _stop_plugin(PLUGIN_INSTANCES.pop(plugin_id))
        refresh_plugin_tool_metadata()

    ENABLED_PLUGINS[plugin_id] = False
    write_plugin_state(PLUGIN_STATE_FILE, ENABLED_PLUGINS)

    return True


def is_plugin_enabled(plugin_id: str) -> bool:
    """Check if a plugin is enabled."""
    return plugin_id in PLUGIN_INSTANCES


def is_plugin_discovered(plugin_id: str) -> bool:
    """Check if a plugin is discovered (exists but may be disabled)."""
    plugin_classes = discover_plugins()
    for plugin_cls in plugin_classes:
        try:
            instance = plugin_cls()
            if instance.metadata.id == plugin_id:
                return True
        except Exception:
            pass
    return False


def reload_plugins() -> dict[str, BasePlugin]:
    """Reload all plugins."""
    # Read before anything stops: a failure here leaves the plugins running.
    plugin_classes = discover_plugins()
    state = read_plugin_state(PLUGIN_STATE_FILE)
    for plugin in PLUGIN_INSTANCES.values():
        _stop_plugin(plugin)
    return _replace_plugins(plugin_classes, state)


def get_loaded_plugins() -> list[dict[str, Any]]:
    """Get list of loaded plugins with metadata."""
    return [
        {
            "id": plugin.metadata.id,
            "name": plugin.metadata.name,
            "version": plugin.metadata.version,
            "description": plugin.metadata.description,
            "author": plugin.metadata.author,
            "tags": plugin.metadata.tags,
            "tools": [t.name for t in plugin.get_tools()],
            "enabled": True,
        }
        for plugin in PLUGIN_INSTANCES.values()
    ]


def get_all_discovered_plugins() -> list[dict[str, Any]]:
    """Get list of all discovered plugins with their status."""
    discovered = []
    plugin_classes = discover_plugins()
    state = read_plugin_state(PLUGIN_STATE_FILE)

    for plugin_cls in plugin_classes:
        try:
            instance = plugin_cls()
            plugin_id = instance.metadata.id
            is_loaded = plugin_id in PLUGIN_INSTANCES

            discovered.append(
                {
                    "id": plugin_id,
                    "name": instance.metadata.name,
                    "version": instance.metadata.version,
                    "description": instance.metadata.description,
                    "author": instance.metadata.author,
                    "tags": instance.metadata.tags,
                    "tools": [t.name for t in instance.get_tools()],
                    "enabled": is_loaded,
                    "manually_disabled": state.get(plugin_id, None) is False,
                }
            )
        except Exception as e:
            log.error("Failed to get plugin info: %s", error_text("plugin_info_failed", e))

    return discovered
