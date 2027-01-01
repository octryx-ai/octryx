"""Workspaces, intakes and knowledge connectors using each named connection."""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Collection, Iterable, Mapping
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import BuiltInToolConfig, Project, WorkItemSyncConfig
from .workspace_routes import effective_connections


@dataclass(frozen=True, slots=True)
class ServedWorkspace:
    name: str
    served_by: Mapping[str, str]  # scope key -> id of the connection serving it there


KnowledgeUsage = Callable[
    [AsyncSession, str, Mapping[str, ServedWorkspace], Collection[str]], Awaitable[dict[str, list[dict]]]
]


async def _active_workspaces(db: AsyncSession, tool: str, project_id: str | None) -> dict[str, str]:
    stmt = (
        select(Project.id, Project.name)
        .join(BuiltInToolConfig, BuiltInToolConfig.project_id == Project.id)
        .where(BuiltInToolConfig.tool_name == tool, BuiltInToolConfig.is_active.is_(True))
    )
    if project_id is not None:
        stmt = stmt.where(Project.id == project_id)
    return {str(pid): str(name or pid) for pid, name in (await db.execute(stmt)).all()}


def _empty() -> dict[str, list]:
    return {"workspaces": [], "knowledge_connectors": [], "work_intakes": []}


async def _work_intakes(db: AsyncSession, usage: dict[str, dict[str, list]]) -> None:
    rows = (
        await db.execute(
            select(WorkItemSyncConfig, Project.name)
            .join(Project, Project.id == WorkItemSyncConfig.project_id)
            .where(WorkItemSyncConfig.connection_id.in_(list(usage)))
            .order_by(Project.name, WorkItemSyncConfig.name)
        )
    ).all()
    for row, workspace_name in rows:
        usage[str(row.connection_id)]["work_intakes"].append(
            {"workspace_id": row.project_id, "workspace_name": str(workspace_name or row.project_id),
             "intake_id": row.id, "name": row.name, "active": bool(row.is_active)}
        )


async def connection_usage(
    db: AsyncSession, tool: str, project_id: str | None, connection_ids: Iterable[str], *,
    knowledge_usage: KnowledgeUsage,
) -> dict[str, dict[str, list]]:
    wanted = set(connection_ids)
    usage = {connection_id: _empty() for connection_id in wanted}
    if not wanted:
        return usage
    await _work_intakes(db, usage)
    workspaces = await _active_workspaces(db, tool, project_id)
    if not workspaces:
        return usage
    served: dict[str, ServedWorkspace] = {}
    for pid, workspace_name in workspaces.items():
        effective = await effective_connections(db, tool, pid)  # the connections available there
        served[pid] = ServedWorkspace(
            workspace_name, {key: connection.id for _, connection, keys in effective for key in keys}
        )
        for _, connection, keys in effective:
            if connection.id in wanted:
                usage[connection.id]["workspaces"].append({"id": pid, "name": workspace_name, "scopes": sorted(keys)})
    for connection_id, connectors in (await knowledge_usage(db, tool, served, wanted)).items():
        usage[connection_id]["knowledge_connectors"].extend(connectors)
    return usage


__all__ = ["KnowledgeUsage", "ServedWorkspace", "connection_usage"]
