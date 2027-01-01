"""Common fields for provider settings."""

from __future__ import annotations

from ..tool_contracts.catalog import TOOL_NAMES_BY_DOMAIN

KNOWLEDGE_IMPORT_FIELDS = [
    "knowledge_import_enabled",
    "knowledge_import_profile",
    "knowledge_import_frequency",
    "knowledge_import_scope",
    "knowledge_import_limits",
    "knowledge_import_retention",
]


def _cloud_tools(keyword: str) -> list[dict[str, str]]:
    # Names only: the text of each tool stays with its definition (admin/connector/tool_catalog_entries.py).
    return [{"name": name} for name in sorted(TOOL_NAMES_BY_DOMAIN.get("connectors", ())) if keyword in name]
