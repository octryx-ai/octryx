"""A checked plugin event into the Workspace's trigger outbox, in the request's transaction."""

from __future__ import annotations

from typing import Any

from octryx_plugins.events_version import stored_version
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import TriggerEvent


async def emit(db: AsyncSession, event: dict[str, Any]) -> str | None:
    from ..flows.trigger_outbox import emit_event

    return await emit_event(db, workspace_id=event["workspace_id"], type=event["type"], dedupe_key=event["dedupe_key"],
                            source=event["source"], subject_kind=event["subject"]["kind"],
                            subject_id=event["subject"]["id"], data=event["data"], external=event["external"],
                            verified=event["verified"], occurred_at=event["occurred_at"])


async def already_taken(db: AsyncSession, *, workspace_id: str, type: str, dedupe_key: str, version: int) -> bool:
    row = (await db.execute(select(TriggerEvent.type, TriggerEvent.data).where(
        TriggerEvent.project_id == workspace_id, TriggerEvent.dedupe_key == dedupe_key))).first()
    return row is not None and row.type == type and stored_version(row.data) == version


__all__ = ["already_taken", "emit"]
