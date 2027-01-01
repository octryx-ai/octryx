"""The published phased workflow a key names in a Workspace."""

from __future__ import annotations

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import FlowDefinition, FlowDefinitionVersion
from .lifecycle import KIND_PHASED


async def published_phased_flow(
    db: AsyncSession, workflow_key: str, project_id: str | None
) -> tuple[FlowDefinition, FlowDefinitionVersion] | None:
    rows = (await db.execute(
        select(FlowDefinition, FlowDefinitionVersion)
        .join(FlowDefinitionVersion, FlowDefinitionVersion.id == FlowDefinition.current_version_id)
        .where(FlowDefinition.key == workflow_key, FlowDefinition.status == "published",
               FlowDefinition.is_active.is_(True), FlowDefinitionVersion.status == "published",
               or_(FlowDefinition.project_id.is_(None), FlowDefinition.project_id == project_id))
    )).all()
    for flow, version in sorted(rows, key=lambda row: 0 if row[0].project_id else 1):
        if dict(version.definition_json or {}).get("execution_kind") == KIND_PHASED:
            return flow, version
    return None


__all__ = ["published_phased_flow"]
