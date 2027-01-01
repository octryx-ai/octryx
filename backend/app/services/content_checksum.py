"""The canonical JSON form of stored content and its checksum. Agent Definition revisions and export packages both pin
content by it, so a change here invalidates every stored checksum."""

from __future__ import annotations

import hashlib
import json
from typing import Any


def canonical_json(payload: Any) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def checksum_for_content(content_json: dict[str, Any]) -> str:
    return hashlib.sha256(canonical_json(content_json).encode("utf-8")).hexdigest()


__all__ = ["canonical_json", "checksum_for_content"]
