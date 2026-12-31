"""Built-in connector configuration stored per project."""

from __future__ import annotations

import json

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import BuiltInToolConfig
from ..connector_policy import list_connector_policies, normalize_connector_policy
from ..secret import resolve_secret_refs
from .connection_fields import global_config_for_scope, without_connection_identity
from .presets import TOOL_CONFIG_PRESETS
from .validation import validate_tool_config

_CONNECTOR_CREDENTIAL_BOUNDARY_TOOL_NAMES = {"bitbucket", "github", "gitlab"}


async def _project_config_for_tool_entry(db: AsyncSession, entry: BuiltInToolConfig) -> dict:
    if entry.tool_name in _CONNECTOR_CREDENTIAL_BOUNDARY_TOOL_NAMES:
        return dict(entry.config or {})
    return await resolve_secret_refs(
        db,
        entry.config,
        tool_name=entry.tool_name,
        project_id=entry.project_id,
        purpose="connector.workspace_config",
    )


def get_default_connector_for_tool(tool_name: str) -> str | None:
    matches: list[str] = []
    for connector_name, preset in TOOL_CONFIG_PRESETS.items():
        for tool in preset.get("tools", []):
            if tool.get("name") == tool_name:
                matches.append(connector_name)
                break
    return matches[0] if len(matches) == 1 else None


async def list_tool_configs(db: AsyncSession, project_id: str | None = None) -> list[BuiltInToolConfig]:
    stmt = select(BuiltInToolConfig).order_by(BuiltInToolConfig.tool_name.asc())
    if project_id is None:
        stmt = stmt.where(BuiltInToolConfig.project_id.is_(None))
    else:
        stmt = stmt.where(BuiltInToolConfig.project_id == project_id)
    result = await db.execute(stmt)
    return result.scalars().all()


async def get_tool_config(db: AsyncSession, tool_name: str, project_id: str | None = None) -> BuiltInToolConfig | None:
    stmt = select(BuiltInToolConfig).where(BuiltInToolConfig.tool_name == tool_name)
    if project_id is None:
        stmt = stmt.where(BuiltInToolConfig.project_id.is_(None))
    else:
        stmt = stmt.where(BuiltInToolConfig.project_id == project_id)
    result = await db.execute(stmt)
    return result.scalar_one_or_none()


async def upsert_tool_config(
    db: AsyncSession,
    *,
    tool_name: str,
    project_id: str | None,
    config: dict,
    description: str = "",
    is_active: bool = True,
) -> BuiltInToolConfig:
    validated_config = validate_tool_config(tool_name, config)
    entry = await get_tool_config(db, tool_name, project_id)
    if not entry:
        entry = BuiltInToolConfig(tool_name=tool_name, project_id=project_id)
        db.add(entry)

    entry.config = validated_config
    entry.description = description.strip() or None
    entry.is_active = is_active
    await db.flush()
    return entry


async def merge_tool_entries(db: AsyncSession, project_id: str | None, config: dict) -> dict:
    # The entries only; ``workspace_connector_config`` adds the named connections a runtime reader needs.
    # A connection comes only from the tool entries, never from Project.config.
    merged = without_connection_identity(config)

    global_configs = await list_tool_configs(db, None)
    if not project_id:
        for entry in global_configs:
            if entry.is_active and entry.config:
                merged.update(await _project_config_for_tool_entry(db, entry))
    else:
        global_by_name = {entry.tool_name: entry for entry in global_configs}
        project_configs = await list_tool_configs(db, project_id)
        for project_entry in project_configs:
            if not project_entry.is_active:
                continue
            global_entry = global_by_name.get(project_entry.tool_name)
            if global_entry and global_entry.is_active and global_entry.config:
                # The credential unit is never mixed across scopes (connection_fields.py).
                global_config = await _project_config_for_tool_entry(db, global_entry)
                merged.update(global_config_for_scope(project_entry.tool_name, global_config, project_entry.config))
            if project_entry.config:
                merged.update(await _project_config_for_tool_entry(db, project_entry))
    policy_entries = [
        *(await list_connector_policies(db, None)),
        *((await list_connector_policies(db, project_id)) if project_id else []),
    ]
    connector_policies: dict[str, dict] = {}
    for entry in policy_entries:
        if entry.is_active:
            connector_policies[entry.connector_name] = normalize_connector_policy(entry.policy if entry.policy else {})
    if connector_policies:
        merged["connector_policies"] = connector_policies
    return merged


def build_tool_config_forms(
    entries: list[BuiltInToolConfig],
    project_id: str | None,
    test_results: dict[str, dict] | None = None,
) -> list[dict]:
    entry_map = {entry.tool_name: entry for entry in entries}
    test_results = test_results or {}
    from ...connector_registry import providers

    testable = {spec.key for spec in providers().values() if spec.connection_test}

    forms = []
    for tool_name, preset in TOOL_CONFIG_PRESETS.items():
        entry = entry_map.get(tool_name)
        config = entry.config if entry and entry.config else preset["example"]
        secret_fields = preset.get("secret_fields", [])
        public_config = {
            key: value for key, value in config.items() if key not in secret_fields and not key.endswith("_secret_ref")
        }
        secret_refs = {
            field_name: config.get(f"{field_name}_secret_ref")
            for field_name in secret_fields
            if config.get(f"{field_name}_secret_ref")
        }
        forms.append(
            {
                "tool_name": tool_name,
                "label": preset["label"],
                "description": preset["description"],
                "fields": preset["fields"],
                "project_id": project_id or "",
                "config_json": json.dumps(public_config, indent=2),
                "is_active": entry.is_active if entry else True,
                "entry": entry,
                "description_value": entry.description if entry and entry.description else "",
                "secret_fields": secret_fields,
                "secret_refs": secret_refs,
                "supports_connection_test": tool_name in testable,
                "test_result": test_results.get(tool_name),
            }
        )
    return forms


__all__ = [
    "TOOL_CONFIG_PRESETS",
    "validate_tool_config",
    "get_default_connector_for_tool",
    "list_tool_configs",
    "get_tool_config",
    "upsert_tool_config",
    "merge_tool_entries",
    "build_tool_config_forms",
]
