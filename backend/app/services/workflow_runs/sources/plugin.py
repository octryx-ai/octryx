"""Plugin sources: a plugin active in the Workspace declares contributes.sources, and the platform (never a model)
calls its MCP server's source_list_items tool as the run's requester. What a plugin reads is always external."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from octryx_plugins.manifest import SOURCE_KEY, SOURCE_TOOL
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ....models.runtime.plugin_install import STATUS_ACTIVE, PluginInstall
from .contract import Source, SourceContractError, SourceRequest, plain_source

PREFIX = "plugin:"


@dataclass(frozen=True, slots=True)
class PluginSource:
    key: str
    title: str
    server: str
    source: str


def plugin_source_key(plugin_id: str, source: str) -> str:
    return f"{PREFIX}{plugin_id}:{source}"


def _parts(key: str) -> tuple[str, str] | None:
    plugin_id, _, source = key.removeprefix(PREFIX).rpartition(":")
    return (plugin_id, source) if key.startswith(PREFIX) and plugin_id and SOURCE_KEY.fullmatch(source) else None


def source_of(key: str) -> Source | None:
    async def adapter(db: AsyncSession, request: SourceRequest) -> dict[str, Any]:
        return await plugin_items(db, request, key)

    return plain_source(key, adapter, external=True, title=key) if _parts(key) else None


async def workspace_plugin_sources(db: AsyncSession, workspace_id: str | None) -> list[PluginSource]:
    # Only an install active in this Workspace counts; a platform install reaches a Workspace by its activation row.
    if not workspace_id:
        return []
    rows = (await db.execute(select(PluginInstall).where(
        PluginInstall.workspace_id == workspace_id, PluginInstall.status == STATUS_ACTIVE))).scalars().all()
    found = []
    for row in rows:
        contributes = dict(dict(row.manifest_json or {}).get("contributes") or {})
        for entry in contributes.get("sources") or []:
            if isinstance(entry, dict) and SOURCE_KEY.fullmatch(str(entry.get("key") or "")):
                found.append(PluginSource(plugin_source_key(row.plugin_key, entry["key"]),
                                          f"{row.name}: {entry.get('title') or entry['key']}",
                                          str(entry.get("server") or ""), entry["key"]))
    return found


async def plugin_source(db: AsyncSession, workspace_id: str | None, key: str) -> PluginSource | None:
    return next((found for found in await workspace_plugin_sources(db, workspace_id) if found.key == key), None)


def _answer(raw: dict[str, Any]) -> dict[str, Any]:
    if raw.get("success") is False:
        raise SourceContractError("source_unavailable", "The plugin's source answered with an error.")
    if isinstance(raw.get("items"), list):
        return raw
    text = next((part.get("text") for part in raw.get("content") or []
                 if isinstance(part, dict) and part.get("type") == "text"), None)
    try:
        answer = json.loads(text) if isinstance(text, str) else None
    except ValueError:
        answer = None
    if not isinstance(answer, dict):
        raise SourceContractError("source_answer_invalid", "The plugin's source answered without a JSON object.")
    return answer


async def plugin_items(db: AsyncSession, request: SourceRequest, key: str) -> dict[str, Any]:
    from .connector_read import connector_answer

    found = await plugin_source(db, request.workspace_id, key)
    if found is None:
        raise SourceContractError("source_unavailable", "The plugin of this source is not active in the Workspace.")
    raw = await connector_answer(db, request, f"mcp__{found.server}__{SOURCE_TOOL}",
                                 {"source": found.source, "query": request.query})
    return _answer(raw)


__all__ = ["PREFIX", "PluginSource", "plugin_items", "plugin_source", "plugin_source_key", "source_of",
           "workspace_plugin_sources"]
