"""Where a named connection is available: its Workspaces and owner as a ``config_effective`` subject."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import ConnectionWorkspace, ConnectorNamedConnection
from .config_effective import Subject


def subject_of(row: ConnectorNamedConnection, workspace_ids: frozenset[str]) -> Subject:
    own = frozenset({row.project_id}) if row.project_id else frozenset()
    return Subject(available_in=str(row.available_in or "all"), workspace_ids=workspace_ids | own,
                   owner_workspace_id=row.owner_workspace_id)


async def connection_workspace_ids(db: AsyncSession, ids: list[str]) -> dict[str, frozenset[str]]:
    found: dict[str, set[str]] = {connection_id: set() for connection_id in ids}
    if ids:
        rows = await db.execute(select(ConnectionWorkspace.connection_id, ConnectionWorkspace.workspace_id)
                                .where(ConnectionWorkspace.connection_id.in_(ids)))
        for connection_id, workspace_id in rows.all():
            found[str(connection_id)].add(str(workspace_id))
    return {key: frozenset(value) for key, value in found.items()}


__all__ = ["connection_workspace_ids", "subject_of"]
