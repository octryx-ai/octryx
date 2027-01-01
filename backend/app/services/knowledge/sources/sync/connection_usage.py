"""Which Source Sync connectors read through a named connection, by connection id."""

from __future__ import annotations

from collections.abc import Collection, Mapping

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .....models.project.knowledge_source_sync import KnowledgeSourceConnector
from ....named_connections.contract import scope_key
from ....named_connections.usage import ServedWorkspace
from .scope_connections import scope_items


def _entry(row: KnowledgeSourceConnector, workspace: ServedWorkspace, connection_id: str) -> dict | None:
    scope = dict(row.scope or {})
    pin = scope.get("connection_id") or None
    keys = [scope_key(row.kind, item) for item in scope_items(row.kind, scope)]
    mine = [key for key in keys if workspace.served_by.get(key) == connection_id]
    if (pin and pin != connection_id) or (not mine and pin != connection_id):
        return None  # pinned to another connection: it never reads with this one
    return {
        "workspace_id": row.project_id,
        "workspace_name": workspace.name,
        "connector_key": row.connector_key,
        "scopes": sorted(mine),
        "pinned": pin == connection_id,
        # Pinned here but some item resolves elsewhere: its runs are refused (connection_pin_mismatch).
        "pin_mismatch": pin == connection_id and len(mine) != len(keys),
    }


async def knowledge_connector_usage(
    db: AsyncSession, tool: str, workspaces: Mapping[str, ServedWorkspace], connection_ids: Collection[str]
) -> dict[str, list[dict]]:
    usage: dict[str, list[dict]] = {connection_id: [] for connection_id in connection_ids}
    if not usage or not workspaces:
        return usage
    rows = (
        await db.execute(
            select(KnowledgeSourceConnector)
            .where(KnowledgeSourceConnector.kind == tool, KnowledgeSourceConnector.project_id.in_(list(workspaces)))
            .order_by(KnowledgeSourceConnector.project_id, KnowledgeSourceConnector.connector_key)
        )
    ).scalars().all()
    for row in rows:
        for connection_id, entries in usage.items():
            entry = _entry(row, workspaces[row.project_id], connection_id)
            if entry is not None:
                entries.append(entry)
    return usage


__all__ = ["knowledge_connector_usage"]
