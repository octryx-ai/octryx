"""The schema version of a plugin event: declared per trigger in the manifest, named by the event, kept on the stored
event. Everything without one (manifests, events and rows from before versions) is version 1."""

from __future__ import annotations

from typing import Any

FIRST_VERSION = 1
MAX_VERSION = 1000
MAX_ACCEPTED = 10
# In the stored event's data. A manifest field starts with a letter, so no plugin can declare or send this key.
VERSION_KEY = "_schema_version"


def is_version(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and FIRST_VERSION <= value <= MAX_VERSION


def declared_versions(entry: dict[str, Any]) -> dict[str, Any] | None:
    current, accepts = entry.get("schema_version", FIRST_VERSION), entry.get("accepts", [])
    if not is_version(current) or not isinstance(accepts, list) or len(accepts) > MAX_ACCEPTED \
            or not all(is_version(value) for value in accepts):
        return None
    others = sorted(set(accepts) - {current})
    declared: dict[str, Any] = {} if current == FIRST_VERSION else {"schema_version": current}
    return {**declared, "accepts": others} if others else declared


def accepted_versions(trigger: dict[str, Any]) -> set[int]:
    return {trigger.get("schema_version", FIRST_VERSION), *(trigger.get("accepts") or [])}


def stamp(version: int) -> dict[str, int]:
    return {} if version == FIRST_VERSION else {VERSION_KEY: version}


def stored_version(data: Any) -> int:
    return int(data.get(VERSION_KEY, FIRST_VERSION)) if isinstance(data, dict) else FIRST_VERSION


__all__ = ["FIRST_VERSION", "MAX_ACCEPTED", "MAX_VERSION", "VERSION_KEY", "accepted_versions", "declared_versions",
           "is_version", "stamp", "stored_version"]
