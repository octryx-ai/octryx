"""The registered tools as the admin panel lists them, and the tools a connector offers under its policy."""

from __future__ import annotations

from functools import cache
from typing import Any

from app import provider_policy

from ....tool_contracts.catalog import TOOL_NAMES_BY_DOMAIN
from ....tool_contracts.metadata import get_tool_definition_metadata
from ....tool_contracts.tool import get_tool_capability_snapshot
from ....tool_definitions.connectors import get_connectors_definitions
from ....tools.registry import TOOL_REGISTRY
from ...tool_config import TOOL_CONFIG_PRESETS, get_default_connector_for_tool

_LABEL_BY_PACKAGE = (
    (".connectors.", "connector"),
    (".admin_impl.", "admin"),
    (".knowledge_impl.", "knowledge"),
    (".office_impl.", "office"),
    (".code_impl.", "workspace"),
    (".runtime_impl.", "runtime"),
)
_LABELLED_MODULES = frozenset({
    "browser", "context_tools", *provider_policy.selected("WORKSPACE_CREDENTIALS"), "diagram", "documents", "grafana", "kubernetes", "loki", "lsp",
    "mcp_bridge", "prometheus", "python_runtime", "session_tools", "sub_agent", "worktree",
})


def tool_definition_domains() -> dict[str, str]:
    return {name: domain for domain, names in TOOL_NAMES_BY_DOMAIN.items() for name in names}


def _source_label(tool: Any, *, default_connector: str | None) -> str | None:
    if default_connector:
        return f"connector:{default_connector}"
    module_name = type(tool).__module__
    for marker, label in _LABEL_BY_PACKAGE:
        if marker in module_name:
            return label
    suffix = module_name.split(".")[-1]
    return suffix if suffix in _LABELLED_MODULES else None


def _description(tool: Any) -> str:
    return str(getattr(tool, "description", "") or "")


def get_tool_catalog() -> list[dict[str, Any]]:
    domains = tool_definition_domains()
    entries: list[dict[str, Any]] = []
    for tool_name, tool in sorted(TOOL_REGISTRY.items()):
        default_connector = get_default_connector_for_tool(tool_name)
        definition = get_tool_definition_metadata(tool_name)
        capabilities = get_tool_capability_snapshot(tool)
        source_label = _source_label(tool, default_connector=default_connector)
        entries.append({
            "name": tool_name,
            "description": _description(tool),
            "default_connector": default_connector,
            "is_core": definition.is_core,
            "change_only": definition.change_only,
            "plan_excluded": definition.plan_excluded,
            "plan_only": definition.plan_only,
            "read_only": capabilities.is_read_only,
            "concurrency_safe": capabilities.is_concurrency_safe,
            "enabled": capabilities.is_enabled,
            "source_label": source_label,
            "domain_label": domains.get(tool_name) or source_label,
        })
    return entries


@cache
def _connector_definition_descriptions() -> dict[str, str]:
    return {name: definition.get("function", {}).get("description", name)
            for name, definition in get_connectors_definitions().items()}


def connector_preset_tools(connector_name: str) -> list[dict[str, str]]:
    # A preset that only names a tool takes the description of the tool's own definition.
    described = _connector_definition_descriptions()
    return [{"name": tool["name"], "description": tool.get("description") or described.get(tool["name"], tool["name"])}
            for tool in TOOL_CONFIG_PRESETS.get(connector_name, {}).get("tools", [])]


def resolve_connector_tools(connector_name: str, policy: dict | None = None) -> list[dict[str, str]]:
    preset = TOOL_CONFIG_PRESETS.get(connector_name, {})
    built_in_names = [tool.get("name") for tool in preset.get("tools", []) if tool.get("name")]
    extra_tools = [
        tool_name
        for tool_name in (policy or {}).get("extra_tools", []) or []
        if isinstance(tool_name, str) and tool_name in TOOL_REGISTRY
    ]
    disabled_tools = {
        tool_name for tool_name in (policy or {}).get("disabled_tools", []) or [] if isinstance(tool_name, str)
    }
    offered = [name for name in dict.fromkeys([*built_in_names, *extra_tools]) if name not in disabled_tools]
    return [{"name": name, "description": _description(TOOL_REGISTRY.get(name))} for name in offered]


__all__ = ["connector_preset_tools", "get_tool_catalog", "resolve_connector_tools", "tool_definition_domains"]
