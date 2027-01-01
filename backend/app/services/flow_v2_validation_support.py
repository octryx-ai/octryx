"""Node contract lookups, edge readers and the raw-secret scan shared by the flow v2 validation."""

from __future__ import annotations

import re
from collections.abc import Iterator
from typing import Any

SECRET_KEY_PATTERN = re.compile(r"(api[_-]?key|password|secret|token|credential|private[_-]?key)", re.IGNORECASE)
SECRET_REF_PATTERN = re.compile(r"^(secret|vault|stored-secret)://[A-Za-z0-9._:/@-]+$")


def _edge_value(edge: dict[str, Any], *keys: str) -> str:
    for key in keys:
        value = str(edge.get(key) or "").strip()
        if value:
            return value
    return ""


def _raw_secret_paths(value: Any, path: tuple[str, ...] = ()) -> Iterator[str]:
    if isinstance(value, dict):
        for key, item in value.items():
            item_path = (*path, str(key))
            if SECRET_KEY_PATTERN.search(str(key)) and isinstance(item, str) and not SECRET_REF_PATTERN.match(item):
                yield "/".join(item_path)
            yield from _raw_secret_paths(item, item_path)
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from _raw_secret_paths(item, (*path, str(index)))


def raw_secret_errors(definition: dict[str, Any]) -> list[dict[str, str]]:
    return [
        {"code": "raw_secret_value", "message": f"Secret-like field {path} must reference a secure secret URI."}
        for path in _raw_secret_paths(definition)
    ]
