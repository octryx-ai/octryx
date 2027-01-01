"""Validate event payloads against the triggers declared in a plugin manifest."""

from __future__ import annotations

import json
import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from .events_version import FIRST_VERSION, MAX_VERSION, accepted_versions, is_version, stamp
from .manifest_triggers import RESERVED_DATA_KEYS

MAX_BODY_BYTES = 64 * 1024
MAX_DATA_BYTES = 16_000
MAX_TEXT = 1000
MAX_ID = 200
MAX_TYPE = 40
FUTURE_SKEW = timedelta(minutes=5)
EVENT_INVALID = "event_invalid"
EVENT_TOO_LARGE = "event_too_large"
TYPE_UNKNOWN = "trigger_type_unknown"
VERSION_UNSUPPORTED = "schema_version_unsupported"
# Fields every trigger may send without declaring them.
ITEM_FIELDS = tuple(name for name in (
    "id", "work_item_id", "title", "kind", "status", "lane", "assignee", "customer", "organization", "created_at",
    "updated_at", "link", "previous") if name not in RESERVED_DATA_KEYS)


class PluginEventRefusedError(Exception):
    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status, self.code, self.message = status, code, message

    def detail(self) -> dict[str, str]:
        return {"state": "denied", "code": self.code, "message": self.message}


@dataclass(frozen=True, slots=True)
class PluginEvent:
    """A checked event. ``occurred_at`` is in UTC; ``data`` holds the kept fields and the schema version's stamp."""

    id: str
    type: str
    schema_version: int
    occurred_at: datetime
    subject_kind: str
    subject_id: str
    data: dict[str, Any]


def _invalid(message: str) -> PluginEventRefusedError:
    return PluginEventRefusedError(422, EVENT_INVALID, message)


def _text(value: Any, name: str, limit: int = MAX_ID) -> str:
    text = str(value if isinstance(value, str | int) and not isinstance(value, bool) else "").strip()
    _check_text(text)
    if not text:
        raise _invalid(f"'{name}' is a non-empty string.")
    if len(text) > limit:
        raise _invalid(f"'{name}' is at most {limit} characters.")
    return text


def _number(value: str) -> float:
    number = float(value)
    if not math.isfinite(number):
        raise _invalid("Event numbers must be finite.")
    return number


def _object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise _invalid("Event fields must have unique names.")
    return result


def _check_text(value: str) -> None:
    if "\x00" in value:
        raise _invalid("Event text cannot contain a null character.")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        raise _invalid("Event text must be valid Unicode.") from None


def parse_event_body(raw: bytes) -> dict[str, Any]:
    if len(raw) > MAX_BODY_BYTES:
        raise PluginEventRefusedError(413, EVENT_TOO_LARGE,
                                      f"A plugin event is at most {MAX_BODY_BYTES // 1024} KB.")
    try:
        body = json.loads(raw or b"{}", parse_constant=_number, parse_float=_number, object_pairs_hook=_object)
    except (ValueError, RecursionError):
        raise _invalid("The body is a JSON object.") from None
    if not isinstance(body, dict):
        raise _invalid("The body is a JSON object.")
    pending = [(body, 0)]
    while pending:
        value, depth = pending.pop()
        if depth > 64:
            raise _invalid("An event cannot exceed 64 nesting levels.")
        if isinstance(value, str):
            _check_text(value)
        elif isinstance(value, list):
            pending.extend((part, depth + 1) for part in value)
        elif isinstance(value, dict):
            pending.extend((part, depth + 1) for part in value)
            pending.extend((part, depth + 1) for part in value.values())
    return body


def event_id(body: Mapping[str, Any]) -> str:
    # Refused, never cut: two ids that differ only past the limit would count as one event, and the second be lost.
    return _text(body.get("id"), "id")


def event_kind(body: Mapping[str, Any]) -> str:
    return _text(body.get("type"), "type", MAX_TYPE)


def event_version(body: Mapping[str, Any]) -> int:
    version = body.get("schema_version", FIRST_VERSION)
    if not is_version(version):
        raise _invalid(f"'schema_version' is a whole number from {FIRST_VERSION} to {MAX_VERSION}.")
    return int(version)


def _occurred_at(value: Any, now: datetime) -> datetime:
    try:
        moment = datetime.fromisoformat(str(value or "").replace("Z", "+00:00"))
    except ValueError:
        raise _invalid("'occurred_at' is an ISO 8601 time with its offset.") from None
    if moment.tzinfo is None:
        raise _invalid("'occurred_at' names its offset (for example Z).")
    try:
        moment = moment.astimezone(UTC)
    except OverflowError:
        raise _invalid("'occurred_at' must be representable in UTC.") from None
    if moment > now + FUTURE_SKEW:
        raise _invalid("'occurred_at' is in the future.")
    return moment


def _data(raw: Any, declared: Iterable[str], version: int) -> dict[str, Any]:
    if raw is None:
        return stamp(version)
    if not isinstance(raw, dict):
        raise _invalid("'data' is an object.")
    allowed = set(ITEM_FIELDS) | set(declared)
    data = {key: (value[:MAX_TEXT] if isinstance(value, str) else value) for key, value in raw.items()
            if key in allowed and (value is None or isinstance(value, str | int | float | bool))}
    for value in data.values():
        if isinstance(value, str):
            _check_text(value)
        elif isinstance(value, float) and not math.isfinite(value):
            raise _invalid("Event numbers must be finite.")
    data.update(stamp(version))  # before the size check: the host cuts larger data down to the item fields
    if len(json.dumps(data, default=str).encode()) > MAX_DATA_BYTES:
        raise _invalid(f"'data' is at most {MAX_DATA_BYTES} bytes.")
    return data


def validate_event(triggers: Iterable[dict[str, Any]], body: Mapping[str, Any], *,
                   now: datetime | None = None) -> PluginEvent:
    """Check ``body`` against ``contributes.triggers`` of a parsed manifest; ``now`` is timezone-aware."""
    kind = event_kind(body)
    trigger = next((item for item in triggers if item.get("type") == kind), None)
    if trigger is None:
        raise PluginEventRefusedError(422, TYPE_UNKNOWN, f"The plugin's manifest declares no trigger '{kind}'.")
    version, accepted = event_version(body), accepted_versions(trigger)
    if version not in accepted:
        raise PluginEventRefusedError(422, VERSION_UNSUPPORTED,
                                      f"The installed plugin takes '{kind}' in schema version "
                                      f"{', '.join(map(str, sorted(accepted)))}, not {version}.")
    subject = body.get("subject")
    return PluginEvent(
        type=kind, schema_version=version,
        occurred_at=_occurred_at(body.get("occurred_at"), now or datetime.now(UTC)),
        subject_kind=trigger["subject_kind"],
        subject_id=_text(subject.get("id") if isinstance(subject, dict) else None, "subject.id"),
        id=event_id(body), data=_data(body.get("data"), trigger.get("fields") or [], version))


__all__ = ["EVENT_INVALID", "EVENT_TOO_LARGE", "FUTURE_SKEW", "ITEM_FIELDS", "MAX_BODY_BYTES", "MAX_DATA_BYTES",
           "MAX_ID", "MAX_TEXT", "MAX_TYPE", "TYPE_UNKNOWN", "VERSION_UNSUPPORTED", "PluginEvent",
           "PluginEventRefusedError", "event_id", "event_kind", "event_version", "parse_event_body", "validate_event"]
