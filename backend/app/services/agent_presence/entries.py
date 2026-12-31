"""One presence entry per person and device: its state, its retention and the collapse of its sessions."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.functions import coalesce

from ...models import AgentPresence

PROFILE_SEAT = "seat"
STATE_ACTIVE = "active"
STATE_IDLE = "idle"
STATE_STOPPED = "stopped"
IDLE_AFTER = timedelta(minutes=10)
PRESENCE_RETENTION = timedelta(days=7)


def displayed_state(row: AgentPresence, now: datetime) -> str:
    if row.state == STATE_ACTIVE and row.last_seen_at is not None and now - row.last_seen_at >= IDLE_AFTER:
        return STATE_IDLE
    return row.state


def entry_id(row: AgentPresence) -> str:
    return str(row.device_key)


def retained(now: datetime) -> Any:
    cutoff = now - PRESENCE_RETENTION
    # Both branches are NULL-free, so NOT(retained) in the sweep is never NULL (SQL three-valued logic).
    return or_(
        and_(AgentPresence.stopped_at.is_not(None), AgentPresence.stopped_at >= cutoff),
        and_(AgentPresence.stopped_at.is_(None), or_(
            AgentPresence.last_seen_at >= cutoff,
            coalesce(AgentPresence.heartbeat_at, AgentPresence.last_seen_at) >= cutoff)),
    )


def collapse_entries(rows: Iterable[Sequence[Any]]) -> list[tuple[Sequence[Any], int]]:
    shown: dict[str, Sequence[Any]] = {}
    running: dict[str, int] = {}
    for result in rows:
        row = result[0]
        key = entry_id(row)
        if key not in shown or (shown[key][0].stopped_at is not None and row.stopped_at is None):
            shown[key] = result  # a running session is shown before a stopped one; order stays by first sighting
        running[key] = running.get(key, 0) + (1 if row.stopped_at is None else 0)
    return [(result, running[key]) for key, result in shown.items()]


async def device_names(db: AsyncSession, device_ids: Iterable[str | None]) -> dict[str, str]:
    from ...models.security.device import UserDevice

    wanted = sorted({device_id for device_id in device_ids if device_id})
    if not wanted:
        return {}
    rows = await db.execute(select(UserDevice.id, UserDevice.name).where(UserDevice.id.in_(wanted)))
    return {device_id: name for device_id, name in rows.all()}


__all__ = [
    "IDLE_AFTER",
    "PRESENCE_RETENTION",
    "PROFILE_SEAT",
    "STATE_ACTIVE",
    "STATE_IDLE",
    "STATE_STOPPED",
    "collapse_entries",
    "device_names",
    "displayed_state",
    "entry_id",
    "retained",
]
