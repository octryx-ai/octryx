"""Canonical repository-relative paths and the checks for path-shaped values."""

from __future__ import annotations

import re

MAX_VALUE_CHARS = 1_024

_NON_LOCAL = re.compile(r'[\x00-\x1f*?${}<>|:"]')


def canonical_path(path: object) -> str | None:
    if not isinstance(path, str) or not path or len(path) > MAX_VALUE_CHARS:
        return None
    path = path.replace("\\", "/")
    if path.startswith("/") or path.endswith("/") or re.search(r"[\x00-\x1f]|^[A-Za-z]:", path):
        return None
    return join_path("", path)


def file_name(path: str) -> str:
    return path.rpartition("/")[2]


def parent_directory(path: str) -> str:
    return path.rpartition("/")[0]


def is_local(value: str) -> bool:
    return bool(value and len(value) <= MAX_VALUE_CHARS and value[0] not in "/\\" and not _NON_LOCAL.search(value))


def join_path(base: str, value: str) -> str | None:
    parts = base.split("/") if base else []
    for part in value.split("/"):
        if part == "..":
            if not parts:
                return None
            parts.pop()
        elif part not in ("", "."):
            parts.append(part)
    return "/".join(parts)
