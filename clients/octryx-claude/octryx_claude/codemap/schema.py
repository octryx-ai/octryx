"""The code map's schema version, its stable ids and canonical JSON: the same input always gives the same bytes."""

from __future__ import annotations

import hashlib
import json
from typing import Any

MAP_VERSION = 1
MAX_FILES = 8000  # the context pack's file cap; beyond it the map says what it left out
MAX_PARSE_BYTES = 1_000_000
HASH_CHARS = 16


def symbol_id(path: str, qual: str) -> str:
    return f"{path}#{qual}"


def short_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:HASH_CHARS]


def _text(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


ORDER_FIELDS = ("id", "path", "file", "test", "caller")


# Records sort by their identity fields, then by the repr of the whole: with sorted keys it is canonical too.
def _order(item: Any) -> tuple:
    if isinstance(item, dict):
        line = item.get("line")
        return (0, *(str(item.get(name, "")) for name in ORDER_FIELDS), line if isinstance(line, int) else -1,
                repr(item))
    return (1, repr(item))


def canonical(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): canonical(value[key]) for key in sorted(value, key=str)}
    if isinstance(value, list | tuple):
        return sorted((canonical(item) for item in value), key=_order)
    return value


def dump(code_map: dict[str, Any]) -> bytes:
    return (_text(canonical(code_map)) + "\n").encode("utf-8")


__all__ = ["HASH_CHARS", "MAP_VERSION", "MAX_FILES", "MAX_PARSE_BYTES", "canonical", "dump", "short_hash",
           "symbol_id"]
