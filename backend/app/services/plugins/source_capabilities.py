"""A plugin's declared sources read by contract: switching the plugin on in a Workspace (the admin's consent, shown in
the install preview) enables each source server's source_list_items there as a 'read' MCP capability."""

from __future__ import annotations

from typing import Any

from octryx_plugins.manifest import SOURCE_TOOL
from sqlalchemy.ext.asyncio import AsyncSession

from ...models.runtime.plugin_install import PluginInstall
from ...time_utils import utc_now
from ..mcp_capability_contract import capability_display_name, capability_source_entity_id
from ..mcp_capability_mirror_rows import (
    MCP_CAPABILITY_MIRROR_SOURCE,
    load_existing_bindings,
    load_existing_types,
    new_capability_binding,
    upsert_capability_type,
)
from ..mcp_governance.capability_policy import MCP_CAPABILITY_SOURCE_ENTITY_TYPE, mcp_capability_binding_key

SOURCE_CAPABILITY = "plugin_source_contract"
READ = "read"


def source_servers(row: PluginInstall) -> list[str]:
    contributes = dict(dict(row.manifest_json or {}).get("contributes") or {})
    return sorted({str(entry.get("server") or "") for entry in contributes.get("sources") or []
                   if isinstance(entry, dict) and entry.get("server")})


def _contract(row: PluginInstall, server: str) -> dict[str, Any]:
    # The tool's schema is the source contract's; the mirror fills the digest when it first sees the server.
    return {"sourceEntityType": MCP_CAPABILITY_SOURCE_ENTITY_TYPE,
            "sourceEntityId": capability_source_entity_id(server, SOURCE_TOOL), "serverName": server,
            "toolName": SOURCE_TOOL, "description": f"Lists items for the sources of the plugin {row.plugin_key}.",
            "inputSchema": {}, "schemaDigest": ""}


async def sync_source_capabilities(db: AsyncSession, row: PluginInstall, active: bool) -> None:
    servers = source_servers(row)
    if not row.workspace_id or not servers:
        return
    keys = [mcp_capability_binding_key(server, SOURCE_TOOL) for server in servers]
    types = await load_existing_types(db, keys)
    bindings = await load_existing_bindings(db, workspace_id=row.workspace_id, keys=keys)
    for server, key in zip(servers, keys, strict=True):
        binding = bindings.get(key)
        if binding is None:
            if not active:
                continue
            capability_type = types.get(key)  # a mirrored contract is never replaced by the placeholder
            if capability_type is None:
                capability_type, _retired = upsert_capability_type(
                    db, types, binding_key=key, display_name=capability_display_name(server, SOURCE_TOOL),
                    contract=_contract(row, server))
            binding = new_capability_binding(
                workspace_id=row.workspace_id, server_name=server, tool_name=SOURCE_TOOL, binding_key=key,
                capability_type=capability_type, display_name=capability_display_name(server, SOURCE_TOOL),
                contract=_contract(row, server), mirrored_at=utc_now().isoformat())
            db.add(binding)
        policy = dict(binding.policy_config or {})
        # Only a binding nobody classified yet (the mirror's) or this one becomes the contract's 'read'.
        if policy.get("source") not in (None, MCP_CAPABILITY_MIRROR_SOURCE, SOURCE_CAPABILITY):
            continue
        binding.policy_config = {**policy, "risk": READ, "source": SOURCE_CAPABILITY, "plugin": row.plugin_key}
        binding.is_enabled = active
    await db.flush()


__all__ = ["SOURCE_CAPABILITY", "source_servers", "sync_source_capabilities"]
