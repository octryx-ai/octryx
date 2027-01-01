"""The Tokens view's data: categories, status tools and the savings rules (``token_rules.json``); how characters count
as tokens belongs to :mod:`app.metrics.token_split`."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from ....metrics.token_split import CHARS_PER_TOKEN, tokens_of

_PATH = Path(__file__).with_name("token_rules.json")


@lru_cache(maxsize=1)
def catalog() -> dict[str, Any]:
    return json.loads(_PATH.read_text(encoding="utf-8"))


def chars_per_token() -> int:
    return CHARS_PER_TOKEN


def categories() -> list[dict[str, str]]:
    return list(catalog().get("categories") or [])


def status_tools() -> frozenset[str]:
    return frozenset(catalog().get("status_tools") or [])


def rules() -> list[dict[str, Any]]:
    return list(catalog().get("rules") or [])


__all__ = ["catalog", "categories", "chars_per_token", "rules", "status_tools", "tokens_of"]
