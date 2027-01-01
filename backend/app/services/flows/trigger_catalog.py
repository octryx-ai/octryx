"""The trigger event types a flow's When can name: static ones registered at import (Work item, Octryx, webhook
events) and families resolved per Workspace (a plugin's types exist only while it is active there)."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ...models.runtime.trigger_work_items import ASSIGNED, CREATED, STATUS_CHANGED, UPDATED

FILTER_FIELDS = ("kind", "status", "status_from", "customer", "assignee", "text")


@dataclass(frozen=True, slots=True)
class EventType:
    type: str
    title: str
    subject_kind: str
    filterable: tuple[str, ...] = FILTER_FIELDS
    external: bool = False
    # Which source keys emit it (empty: the type names its source itself, e.g. octryx.run.failed).
    sources: tuple[str, ...] = field(default_factory=tuple)

    def view(self) -> dict[str, Any]:
        return {"type": self.type, "title": self.title, "subject_kind": self.subject_kind,
                "filterable": list(self.filterable), "external": self.external, "sources": list(self.sources)}


Resolve = Callable[[AsyncSession, str], Awaitable[list[EventType]]]
_TYPES: dict[str, EventType] = {}
_FAMILIES: dict[str, Resolve] = {}
# Whether a static type may be bound in a Workspace (e.g. a source type only where that source is bound).
_AVAILABLE: dict[str, Callable[[AsyncSession, str], Awaitable[bool]]] = {}


def register_event_type(event_type: EventType, *,
                        available: Callable[[AsyncSession, str], Awaitable[bool]] | None = None) -> None:
    _TYPES[event_type.type] = event_type
    if available is not None:
        _AVAILABLE[event_type.type] = available


def register_event_family(prefix: str, resolve: Resolve) -> None:
    _FAMILIES[prefix] = resolve


def unregister_event_type(type_: str) -> None:
    _TYPES.pop(type_, None)
    _AVAILABLE.pop(type_, None)


def unregister_event_family(prefix: str) -> None:
    _FAMILIES.pop(prefix, None)


async def bindable_types(db: AsyncSession, workspace_id: str) -> list[EventType]:
    offered = [event_type for name, event_type in _TYPES.items()
               if name not in _AVAILABLE or await _AVAILABLE[name](db, workspace_id)]
    for resolve in _FAMILIES.values():
        offered.extend(await resolve(db, workspace_id))
    return sorted(offered, key=lambda event_type: event_type.type)


for _type, _title in ((CREATED, "A new Work item"), (STATUS_CHANGED, "A Work item's status changes"),
                      (ASSIGNED, "A Work item is assigned"), (UPDATED, "A Work item changes")):
    # External by default: a Work item may come from a service desk; naming an internal source says otherwise.
    register_event_type(EventType(_type, _title, "work_item", external=True))

__all__ = ["FILTER_FIELDS", "EventType", "bindable_types", "register_event_family",
           "register_event_type", "unregister_event_family", "unregister_event_type"]
