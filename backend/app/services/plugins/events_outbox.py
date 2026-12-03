"""A checked plugin event into the Workspace's trigger outbox, in the request's transaction."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession


async def emit(db: AsyncSession, event: dict[str, Any]) -> str | None:
    from ..flows.trigger_outbox import emit_event

    return await emit_event(db, workspace_id=event["workspace_id"], type=event["type"], dedupe_key=event["dedupe_key"],
                            source=event["source"], subject_kind=event["subject"]["kind"],
                            subject_id=event["subject"]["id"], data=event["data"], external=event["external"],
                            verified=event["verified"], occurred_at=event["occurred_at"])


__all__ = ["emit"]
