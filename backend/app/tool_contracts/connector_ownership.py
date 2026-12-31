"""Connector ownership for connector tools whose definitions live in shared modules."""

from __future__ import annotations

from . import provider_modules, providers


def _owners():
    owners = {}
    shared = {}
    for key, spec in providers().items():
        policy = provider_modules("policy", point="tools.policy").get(key)
        names = {name for _, name, _ in spec.tools}
        for tool, owner in getattr(policy, "OWNERS", {}).items():
            if tool not in names or tool in owners:
                raise ValueError(f"Invalid activation owner for {tool}")
            owners[tool] = owner
        # Unspecified tools inherit the package owner and must pass its activation checks.
        for tool in names:
            owners.setdefault(tool, key)
        if spec.workspace_tool:
            extra = getattr(policy, "WORKSPACE_TOOL", None)
            if not extra or extra in owners:
                raise ValueError(f"Invalid workspace tool for {key}")
            owners[extra] = key
        for tool in getattr(policy, "SHARED_TOOLS", ()):
            if tool not in names:
                raise ValueError(f"Invalid shared tool {tool}")
            shared.setdefault(owners[tool], []).append(tool)
    return owners, {key: tuple(names) for key, names in shared.items()}


INSTALLED_OWNERS, CONNECTOR_TOOL_OWNERSHIP = _owners()


def _connector_by_owned_tool() -> dict[str, str]:
    owners: dict[str, str] = {}
    for connector, tool_names in CONNECTOR_TOOL_OWNERSHIP.items():
        for tool_name in tool_names:
            if tool_name in owners:
                raise ValueError(f"Tool {tool_name} is owned by both {owners[tool_name]} and {connector}")
            owners[tool_name] = connector
    return owners


CONNECTOR_BY_OWNED_TOOL: dict[str, str] = _connector_by_owned_tool()

# Owners whose connection serves platform services only (``named_connections.descriptors.SERVICE_ONLY_CONNECTORS``):
# they have no activation path, so their tools stay defined but are never offered to chat or agents.
SERVICE_ONLY_TOOL_CONNECTORS = frozenset(p.key for p in providers().values() if p.service_only)
SERVICE_ONLY_TOOLS = frozenset(
    tool_name for tool_name, connector in CONNECTOR_BY_OWNED_TOOL.items() if connector in SERVICE_ONLY_TOOL_CONNECTORS
)

__all__ = ["CONNECTOR_BY_OWNED_TOOL", "CONNECTOR_TOOL_OWNERSHIP", "SERVICE_ONLY_TOOLS", "SERVICE_ONLY_TOOL_CONNECTORS"]
