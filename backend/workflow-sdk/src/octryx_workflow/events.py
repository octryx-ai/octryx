"""Stable event identities and ordered, exclusive replay positions."""

from collections.abc import Awaitable, Callable, Iterable, Mapping
from dataclasses import dataclass
from typing import Any
from uuid import UUID, uuid5


@dataclass(frozen=True, slots=True)
class Delivery:
    event_id: str
    cursor: str
    payload: Mapping[str, Any]


@dataclass(frozen=True, slots=True)
class EventStream:
    namespace: UUID
    width: int = 12

    def __post_init__(self) -> None:
        if type(self.width) is not int or not 1 <= self.width <= 64:
            raise ValueError("cursor width must be between 1 and 64")

    def event_id(self, key: str) -> str:
        """The host supplies the durable, unique identity of one logical delivery."""
        if not key:
            raise ValueError("event key is required")
        return str(uuid5(self.namespace, key))

    def cursor(self, raw: str) -> str | None:
        """Normalize a client position for lexical ordering in storage."""
        if not isinstance(raw, str):
            return None
        value = raw.strip()
        return value.zfill(self.width) if value.isascii() and value.isdigit() and len(value) <= self.width else None

    def next_cursor(self, last: str | None) -> str:
        """Call under the host's stream lock. Never wrap or break lexical order."""
        previous = self.cursor("0" if last is None else last)
        if previous is None:
            raise ValueError("invalid stored event cursor")
        following = self.cursor(str(int(previous) + 1))
        if following is None:
            raise OverflowError("event cursor exhausted")
        return following

    async def replay(self, after: str, events: Iterable[Delivery], send: Callable[[Delivery], Awaitable[None]]) -> str:
        """Deliver a filtered, ordered batch. Only a fully sent batch returns an acknowledgement cursor."""
        start = self.cursor(after)
        if start is None:
            raise ValueError("invalid replay position")
        position = start
        seen: dict[str, str] = {}
        for event in events:
            cursor = self.cursor(event.cursor)
            if cursor is None or not event.event_id:
                raise ValueError("missing event identity or invalid cursor")
            if seen.get(event.event_id) == cursor:
                continue
            if cursor <= start and event.event_id not in seen:
                seen[event.event_id] = cursor  # acknowledged already; its identity must not return later
                continue
            if cursor <= position or event.event_id in seen:
                raise ValueError("conflicting or unordered event delivery")
            await send(event)
            seen[event.event_id] = cursor
            position = cursor
        return position
