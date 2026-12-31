"""A plugin with conflicting names cannot load. Dispatch and listing use the same ownership checks."""

import logging
from collections.abc import Iterable, Iterator
from typing import Any, NamedTuple

from octryx_plugins import BasePlugin

from app.services.error_facts import error_text
from app.tool_contracts.metadata import ToolDefinitionMetadata
from app.tool_contracts.plugin_tool_names import plugin_tool_name_key, plugin_tool_name_refusal

log = logging.getLogger(__name__)

_BRIDGE_OWNED_PLUGIN_IDS = frozenset({"mcp"})
_VALID_PLUGIN_TOOL_RISKS = frozenset({"read", "write", "admin"})


class PluginConflictError(ValueError):
    # The plugin may not be loaded: its id or one of its tool names belongs to something else.
    pass


class PluginTool(NamedTuple):
    plugin: BasePlugin
    definition: Any
    metadata: ToolDefinitionMetadata


def normalized_plugin_id(plugin: BasePlugin) -> str:
    return str(getattr(getattr(plugin, "metadata", None), "id", "") or "").strip().lower()


def model_visible_plugins(plugins: Iterable[BasePlugin]) -> Iterator[BasePlugin]:
    return (plugin for plugin in plugins if normalized_plugin_id(plugin) not in _BRIDGE_OWNED_PLUGIN_IDS)


def _tool_metadata(plugin_id: str, tool_def: Any) -> ToolDefinitionMetadata | None:
    risk = str(getattr(tool_def, "risk", "") or "").strip().lower()
    if risk not in _VALID_PLUGIN_TOOL_RISKS or not plugin_id:
        return None
    scopes = tuple(
        str(scope or "").strip()
        for scope in (getattr(tool_def, "scopes", ()) or ())
        if str(scope or "").strip()
    )
    mutates_state = getattr(tool_def, "mutates_state", None)
    audit_required = getattr(tool_def, "audit_required", None)
    return ToolDefinitionMetadata(
        is_core=False,
        owner_type="plugin",
        source="plugin",
        risk=risk,
        approval_required=risk in {"write", "admin"},
        required_config=str(getattr(tool_def, "required_config", "") or f"plugin:{plugin_id}"),
        scopes=scopes or (f"plugin:{plugin_id}",),
        mutates_state=risk in {"write", "admin"} if mutates_state is None else bool(mutates_state),
        filesystem_access=str(getattr(tool_def, "filesystem_access", "none") or "none"),
        network_access=str(getattr(tool_def, "network_access", "none") or "none"),
        audit_required=risk in {"write", "admin"} if audit_required is None else bool(audit_required),
    )


def _claim_tools(plugin: BasePlugin, taken: Iterable[str]) -> tuple[dict[str, PluginTool], list[str]]:
    # (the plugin's governed tools whose names are free, by name key; why each other one is refused)
    unavailable = set(taken)
    claimed: dict[str, PluginTool] = {}
    refusals: list[str] = []
    plugin_id = normalized_plugin_id(plugin)
    for tool_def in plugin.get_tools():
        metadata = _tool_metadata(plugin_id, tool_def)
        if metadata is None:
            continue
        refusal = plugin_tool_name_refusal(tool_def.name)
        if refusal is None and plugin_tool_name_key(tool_def.name) in unavailable:
            refusal = "is already used by a plugin tool"
        if refusal is not None:
            refusals.append(f"tool name {tool_def.name!r} {refusal}")
            continue
        key = plugin_tool_name_key(tool_def.name)
        unavailable.add(key)
        claimed[key] = PluginTool(plugin, tool_def, metadata)
    return claimed, refusals


def claimed_tools(plugins: Iterable[BasePlugin]) -> list[PluginTool]:
    # The tools the plugins offer now; a plugin whose tools cannot be read offers none.
    offered: dict[str, PluginTool] = {}
    for plugin in model_visible_plugins(plugins):
        try:
            claimed, refusals = _claim_tools(plugin, offered)
        except Exception as exc:  # plugin code: whatever it raises must not take the other plugins' tools down
            log.error("Failed to read the tools of plugin %s: %s", normalized_plugin_id(plugin),
                      error_text("plugin_tools_failed", exc))
            continue
        offered.update(claimed)
        if refusals:
            log.warning("Plugin %s: %s", normalized_plugin_id(plugin), "; ".join(refusals))
    return list(offered.values())


def require_free_plugin_id(plugin: BasePlugin, loaded: Iterable[BasePlugin]) -> None:
    plugin_id = normalized_plugin_id(plugin)
    if any(normalized_plugin_id(other) == plugin_id for other in loaded):
        raise PluginConflictError(f"plugin id {plugin_id!r} is already used by a loaded plugin")


def require_free_tool_names(plugin: BasePlugin, loaded: Iterable[BasePlugin]) -> None:
    taken = {plugin_tool_name_key(tool.definition.name) for tool in claimed_tools(loaded)}
    for visible in model_visible_plugins([plugin]):
        _, refusals = _claim_tools(visible, taken)
        if refusals:
            raise PluginConflictError("; ".join(refusals))


def offered_definition(tool: PluginTool) -> dict[str, Any]:
    # The model-facing definition of a plugin tool, with the metadata the policies read.
    metadata = tool.metadata
    return {
        "type": "function",
        "function": {
            "name": tool.definition.name,
            "description": tool.definition.description,
            "parameters": tool.definition.parameters,
        },
        "metadata": {
            "owner_type": metadata.owner_type,
            "source": metadata.source,
            "risk": metadata.risk,
            "required_config": metadata.required_config,
            "scopes": list(metadata.scopes),
            "mutates_state": metadata.mutates_state,
            "filesystem_access": metadata.filesystem_access,
            "network_access": metadata.network_access,
            "audit_required": metadata.audit_required,
        },
    }


__all__ = [
    "PluginConflictError",
    "PluginTool",
    "claimed_tools",
    "model_visible_plugins",
    "normalized_plugin_id",
    "offered_definition",
    "require_free_plugin_id",
    "require_free_tool_names",
]
