"""Allowed range of a configured change size limit, in lines."""

from typing import Any

MAX_LIMIT = 100_000


def valid_limit(value: Any) -> bool:
    return type(value) is int and 0 <= value <= MAX_LIMIT
