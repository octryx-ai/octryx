"""Read only the search envelope. Decision evidence has independent, nested states."""

from __future__ import annotations

import json
import re
from typing import Any

_HEADER = re.compile(r"^Wall time: [0-9.]+ seconds\s+Output:\s*")
_CUT = "\n...[truncated]...\n"


def _legacy_head(text: str) -> dict[str, Any]:
    # Older transcripts retain a head and a tail. Only accept complete root fields
    # before the cut. Never search inside a passage or join the two fragments.
    decoder = json.JSONDecoder()
    head = text.partition(_CUT)[0]
    if not head.startswith("{"):
        return {}
    fields = {}
    rest = head[1:].lstrip()
    while rest:
        key, end = decoder.raw_decode(rest)
        rest = rest[end:].lstrip()
        if not isinstance(key, str) or not rest.startswith(":"):
            return {}
        rest = rest[1:].lstrip()
        value, end = decoder.raw_decode(rest)
        rest = rest[end:].lstrip()
        if not rest.startswith((",", "}")):
            return {}
        fields[key] = value
        if "state" in fields and "result_count" in fields:
            return fields
        rest = rest[1:].lstrip()
    return {}


def search_count(text: str, *, excerpt: bool = False) -> int | None:
    text = _HEADER.sub("", text.strip(), count=1)
    try:
        data = _legacy_head(text) if excerpt and _CUT in text else json.loads(text)
        if not isinstance(data, dict) or data.get("isError") or data.get("is_error"):
            return None
        if "state" not in data and isinstance(data.get("content"), list):
            blocks = data["content"]
            if len(blocks) != 1 or not isinstance(blocks[0], dict) or blocks[0].get("type") != "text":
                return None
            data = json.loads(blocks[0].get("text", ""))
        if not isinstance(data, dict) or data.get("state") != "ok":
            return None
        count = data.get("result_count")
        return count if type(count) is int and count >= 0 else None
    except (TypeError, ValueError, RecursionError):
        return None
