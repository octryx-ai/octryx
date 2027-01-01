"""Team trend facts from Work item changes, counted once per outbox event in the dispatcher's pass: opened, closed,
blocked and cycle time per assignee and per customer organisation (else the requester), under keys, never names."""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ...models import TriggerEvent
from ...models.runtime.team_facts import TeamFactDaily
from ...models.runtime.trigger_work_items import ASSIGNED, CREATED, LANE_CHANGED
from .store import add_facts, customer_key, person_key

BLOCKED = "blocked"
# The lanes that count as closed in the facts: the states Secure Work treats as terminal (a test compares the two).
CLOSED_LANES = frozenset({"done", "completed", "cancelled", "canceled", "rejected", "superseded"})
# The whole Workspace's row, so a team total also counts what nobody is assigned and no customer asked for.
TEAM, TEAM_KEY = "team", "workspace"
ITEM_KIND_CHARS = 60


def _moment(value: Any) -> datetime | None:
    try:
        moment = value if isinstance(value, datetime) else datetime.fromisoformat(str(value))
    except (TypeError, ValueError):
        return None
    return moment.astimezone(UTC).replace(tzinfo=None) if moment.tzinfo else moment


async def _subjects(db: AsyncSession, event: TriggerEvent, data: dict[str, Any], *, people: bool = True,
                    customers: bool = True) -> list[tuple[str, str]]:
    workspace_id, keys = event.project_id, [(TEAM, TEAM_KEY)] if customers else []
    if people and str(data.get("assignee") or "").strip():
        keys.append(("person", await person_key(db, workspace_id, event.source, display=data["assignee"])))
    organization = dict(data.get("organization") or {}) if customers and event.external else {}
    if organization.get("id") or organization.get("name"):
        keys.append(("customer", await customer_key(db, workspace_id, event.source, organisation_id=organization.get(
            "id"), organisation_name=organization.get("name"))))
    elif customers and event.external and str(data.get("customer") or "").strip():
        keys.append(("requester", await customer_key(db, workspace_id, event.source, requester=data["customer"])))
    return [(kind, key) for kind, key in keys if key]


async def _add(db: AsyncSession, event: TriggerEvent, data: dict[str, Any], subjects: list[tuple[str, str]],
               day: date, **increments: int) -> None:
    item_kind = str(data.get("kind") or "")[:ITEM_KIND_CHARS]
    for subject_kind, subject_key in subjects:
        await add_facts(db, TeamFactDaily, workspace_id=event.project_id, day=day,
                        key={"subject_kind": subject_kind, "subject_key": subject_key, "item_kind": item_kind},
                        **increments)


async def _closed(db: AsyncSession, event: TriggerEvent, data: dict[str, Any], subjects: list[tuple[str, str]],
                  at: datetime) -> None:
    created = _moment(data.get("created_at"))
    cycle = {"cycle_seconds_sum": max(0, int((at - created).total_seconds())), "cycle_count": 1} if created else {}
    await _add(db, event, data, subjects, at.date(), closed=1, **cycle)


async def record_team_facts(db: AsyncSession, event: TriggerEvent) -> None:
    if event.subject_kind != "work_item" or event.type not in (CREATED, ASSIGNED, LANE_CHANGED):
        return
    data, at = dict(event.data or {}), _moment(event.occurred_at)
    lane, before = data.get("lane"), dict(data.get("previous") or {}).get("lane")
    if event.type == ASSIGNED:
        await _add(db, event, data, await _subjects(db, event, data, customers=False), at.date(), opened=1)
        return
    subjects = await _subjects(db, event, data)
    if event.type == CREATED:
        # An imported item counts on the day it was made in its system, and closed on its last change there.
        await _add(db, event, data, subjects, (_moment(data.get("created_at")) or at).date(), opened=1)
        if lane in CLOSED_LANES:
            await _closed(db, event, data, subjects, _moment(data.get("updated_at")) or at)
    elif lane in CLOSED_LANES and before not in CLOSED_LANES:
        await _closed(db, event, data, subjects, at)
    if lane == BLOCKED and before != BLOCKED:
        await _add(db, event, data, subjects, at.date(), blocked=1)


__all__ = ["CLOSED_LANES", "TEAM", "TEAM_KEY", "record_team_facts"]
