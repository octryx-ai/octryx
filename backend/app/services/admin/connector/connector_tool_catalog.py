"""The tool catalog of the admin panel: a connector's tools appear only while that connector is active."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ....tools.visibility import tool_visibility_decision
from ...connector_policy import list_connector_policies, normalize_connector_policy
from ...tool_config import TOOL_CONFIG_PRESETS, list_tool_configs
from ._admin_connector_activation import (
    _DEFAULT_ACTIVE_CONNECTORS,
    build_connector_runtime_project_config,
    list_connector_activation_states,
)
from .tool_catalog_entries import get_tool_catalog

__all__ = ["list_tool_catalog_payload"]


def _tool_connector_names(connector_policies: dict[str, dict[str, Any]] | None = None) -> dict[str, set[str]]:
    tool_connectors: dict[str, set[str]] = {}
    for connector_name, preset in TOOL_CONFIG_PRESETS.items():
        for tool in preset.get("tools", []):
            tool_name = str(tool.get("name") or "").strip()
            if tool_name:
                tool_connectors.setdefault(tool_name, set()).add(connector_name)
    for connector_name, policy in (connector_policies or {}).items():
        for tool_name in policy.get("extra_tools") or []:
            normalized_tool_name = str(tool_name or "").strip()
            if normalized_tool_name:
                tool_connectors.setdefault(normalized_tool_name, set()).add(connector_name)
    return tool_connectors


def _is_connector_only_catalog_entry(entry: dict[str, Any], connector_names: set[str]) -> bool:
    if not connector_names:
        return False
    source_label = str(entry.get("source_label") or "").strip()
    return not source_label or source_label == "connector" or source_label.startswith("connector:")


def _active_connector_names(entries: list[Any]) -> set[str]:
    states = list_connector_activation_states(entries)
    return {state["connector_name"] for state in states if state["is_runtime_visible"]}


async def list_tool_catalog_payload(db: AsyncSession) -> list[dict[str, Any]]:
    config_entries = await list_tool_configs(db, None)
    active_connectors = _active_connector_names(config_entries)
    policy_entries = await list_connector_policies(db, None)
    active_connector_policies = {
        entry.connector_name: normalize_connector_policy(entry.policy if entry.policy else {})
        for entry in policy_entries
        if entry.is_active
    }
    runtime_project_config = build_connector_runtime_project_config(config_entries)
    if active_connector_policies:
        runtime_project_config["connector_policies"] = active_connector_policies
    tool_connectors = _tool_connector_names(active_connector_policies)
    visible_entries: list[dict[str, Any]] = []
    for raw_entry in get_tool_catalog():
        entry = dict(raw_entry)
        if entry.get("enabled") is False:
            continue
        tool_name = str(entry.get("name") or "").strip()
        connector_names = tool_connectors.get(tool_name, set())
        active_entry_connectors = sorted(connector_names.intersection(active_connectors))
        disabled_entry_connectors = sorted(
            connector_name
            for connector_name in active_entry_connectors
            if tool_name in set(active_connector_policies.get(connector_name, {}).get("disabled_tools") or [])
        )
        active_entry_connectors = [
            connector_name
            for connector_name in active_entry_connectors
            if connector_name not in disabled_entry_connectors
        ]
        runtime_visibility = tool_visibility_decision(tool_name, runtime_project_config)
        if _is_connector_only_catalog_entry(entry, connector_names):
            if not active_entry_connectors:
                continue
            if not runtime_visibility.visible:
                continue
            entry["connectors"] = [name for name in active_entry_connectors if name not in _DEFAULT_ACTIVE_CONNECTORS]
        else:
            entry["connectors"] = []
        entry["runtime_visibility"] = runtime_visibility.to_dict()
        entry["connector_visibility"] = {
            "active_connectors": active_entry_connectors,
            "disabled_connectors": disabled_entry_connectors,
        }
        visible_entries.append(entry)
    return visible_entries
