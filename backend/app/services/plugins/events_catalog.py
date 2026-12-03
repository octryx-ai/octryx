"""The event types plugins offer a Workspace: ``plugin:<plugin id>:<type>`` for every trigger of a plugin active in
it, resolved per Workspace (a plugin switched off takes its types with it; nothing is ever unregistered)."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import PluginInstall
from ...models.runtime.plugin_install import STATUS_ACTIVE
from ..flows.trigger_catalog import EventType, register_event_family

PREFIX = "plugin:"


def event_type(plugin_key: str, kind: str) -> str:
    return f"{PREFIX}{plugin_key}:{kind}"


async def workspace_event_types(db: AsyncSession, workspace_id: str | None) -> list[EventType]:
    if not workspace_id:
        return []
    rows = (await db.execute(select(PluginInstall).where(
        PluginInstall.workspace_id == workspace_id, PluginInstall.status == STATUS_ACTIVE))).scalars().all()
    types = []
    for row in rows:
        for trigger in dict(dict(row.manifest_json or {}).get("contributes") or {}).get("triggers") or []:
            title = f"{row.name}: {trigger.get('title') or trigger['type']}"
            types.append(EventType(event_type(row.plugin_key, trigger["type"]), title, trigger["subject_kind"],
                                   external=True, sources=(f"{PREFIX}{row.plugin_key}",)))
    return types


register_event_family(PREFIX, workspace_event_types)

__all__ = ["PREFIX", "event_type", "workspace_event_types"]
