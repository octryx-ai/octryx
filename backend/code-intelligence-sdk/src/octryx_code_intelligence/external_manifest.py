"""Strict reader for the versioned external configuration. Callers supply all text; no I/O happens here.

The document only names external schemas and runtime profiles. It has no field for DDL, URLs or credentials.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from .external_schema import SchemaBinding
from .runtime_profile import RuntimeProfile

MAX_CONFIG_CHARS = 1_000_000
MAX_SCHEMAS = 100
MAX_PROFILES = 100
MAX_PROFILE_ENTRIES = 10_000
_SCHEMA_TYPES = {"source": str, "anchor": str, "dialect": str}
_PROFILE_TYPES = {"name": str, "roots": dict, "mounts": list, "volumes": dict}
_MOUNT_TYPES = {
    "name": str,
    "mountPath": str,
    "subPath": str,
    "readOnly": bool,
    "recursiveReadOnly": str,
    "mountPropagation": str,
}


@dataclass(frozen=True, slots=True)
class ExternalConfig:
    """External schemas and runtime profiles. Any malformed entry raises ``ValueError`` instead of being ignored.

    Messages never contain supplied data. Whether an anchor belongs to a SQL plan is checked when it is bound.
    """

    schemas: tuple[SchemaBinding, ...] = ()
    profiles: tuple[RuntimeProfile, ...] = ()

    def __post_init__(self) -> None:
        _check_items(self.schemas, SchemaBinding, MAX_SCHEMAS, "schemas")
        _check_items(self.profiles, RuntimeProfile, MAX_PROFILES, "profiles")
        if len({item.source.casefold() for item in self.schemas}) != len(self.schemas):
            raise ValueError("external schema sources must be unique")
        if len({item.name.casefold() for item in self.profiles}) != len(self.profiles):
            raise ValueError("runtime profile names must be unique")
        _check_bindings(self.profiles)


def load_external_config(text: str) -> ExternalConfig:
    """Build the configuration described by ``text``.

    Any defect raises ``ValueError``. Messages never contain supplied data.
    """
    data = _read_document(text)
    schemas = _read_items(data, "schemas", _SCHEMA_TYPES, MAX_SCHEMAS)
    profiles = _read_items(data, "profiles", _PROFILE_TYPES, MAX_PROFILES)
    if not all(map(_has_typed_entries, profiles)):
        raise ValueError("runtime profile has invalid roots, mounts or volumes")
    if sum(len(item[key]) for item in profiles for key in ("roots", "mounts", "volumes")) > MAX_PROFILE_ENTRIES:
        raise ValueError("runtime profiles have too many entries")
    try:
        bindings = tuple(SchemaBinding(**item) for item in schemas)
        runtimes = tuple(RuntimeProfile(**{**item, "mounts": tuple(item["mounts"])}) for item in profiles)
    except ValueError:
        bindings = None  # Raised below, so the original error and its data are not chained.
    if bindings is None:
        raise ValueError("external configuration has an invalid schema or profile")
    return ExternalConfig(bindings, runtimes)


def _read_document(text: str) -> dict[str, Any]:
    if not isinstance(text, str):
        raise ValueError("external configuration must be text")
    if len(text) > MAX_CONFIG_CHARS:
        raise ValueError("external configuration is too large")
    try:
        data = json.loads(text.removeprefix("\ufeff"), object_pairs_hook=_unique_keys)
    except (ValueError, RecursionError):
        data = None
    if not isinstance(data, dict):
        raise ValueError("external configuration must be a JSON object without duplicate keys")
    if type(data.get("version")) is not int or data["version"] != 1:
        raise ValueError("unsupported external configuration version")
    if not data.keys() <= {"version", "schemas", "profiles"}:
        raise ValueError("external configuration has an unknown field")
    return data


def _unique_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate key")
    return result


def _read_items(data: dict[str, Any], key: str, types: dict[str, type], limit: int) -> list[dict[str, Any]]:
    items = data.get(key, [])
    if not isinstance(items, list):
        raise ValueError(f"external configuration {key} must be a list")
    if len(items) > limit:
        raise ValueError(f"external configuration has too many {key}")
    if not all(isinstance(item, dict) and item.keys() == types.keys() and _has_types(item, types) for item in items):
        raise ValueError(f"external configuration {key} have missing, unknown or mistyped fields")
    return items


def _has_types(item: dict[str, Any], types: dict[str, type]) -> bool:
    return all(type(value) is types.get(key) for key, value in item.items())


def _has_typed_entries(profile: dict[str, Any]) -> bool:
    directories = (*profile["roots"].values(), *profile["volumes"].values())
    if not all(isinstance(directory, str) for directory in directories):
        return False
    return all(isinstance(mount, dict) and _has_types(mount, _MOUNT_TYPES) for mount in profile["mounts"])


def _check_items(items: object, kind: type, limit: int, label: str) -> None:
    if not isinstance(items, tuple) or not all(isinstance(item, kind) for item in items):
        raise ValueError(f"external configuration {label} must be a tuple of the declared type")
    if len(items) > limit:
        raise ValueError(f"external configuration has too many {label}")


def _check_bindings(profiles: tuple[RuntimeProfile, ...]) -> None:
    """Resolve every profile once, so that a defect surfaces here and not at first use."""
    try:
        size = sum(len(item.roots) + len(item.mounts) + len(item.volumes) for item in profiles)
        if size <= MAX_PROFILE_ENTRIES:
            for item in profiles:
                item.bindings()
    except (AttributeError, TypeError, ValueError):
        size = None  # Raised below, so the original error and its data are not chained.
    if size is None:
        raise ValueError("runtime profile has invalid roots, mounts or volumes")
    if size > MAX_PROFILE_ENTRIES:
        raise ValueError("runtime profiles have too many entries")


__all__ = [
    "MAX_CONFIG_CHARS",
    "MAX_PROFILES",
    "MAX_PROFILE_ENTRIES",
    "MAX_SCHEMAS",
    "ExternalConfig",
    "load_external_config",
]
