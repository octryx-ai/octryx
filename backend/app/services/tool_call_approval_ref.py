"""What admitted one exact tool call: written by the approval gate, taken once by the tool's audit row."""

from __future__ import annotations

import hashlib
import json
from typing import Any


def build_change_request_fingerprint(tool_name: str, payload: Any) -> str:
    try:
        normalized = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str)
    except TypeError:
        normalized = str(payload)
    return hashlib.sha256(f"{tool_name}:{normalized}".encode()).hexdigest()


def enforced_approval_mark(tool_name: str, payload: Any) -> str:
    return "tool:" + build_change_request_fingerprint(tool_name, payload)


# Remembers what admitted this call (``approval_id`` or ``write_plan_id``) for the tool's own audit row.
def record_approval_ref(context: Any, tool_name: str, payload: Any, **ref: str | None) -> None:
    refs = getattr(context, "approval_refs", None)
    values = {key: str(value) for key, value in ref.items() if value}
    if isinstance(refs, dict) and values:
        refs[enforced_approval_mark(tool_name, payload)] = values


# What admitted this call, once (empty when nothing had to: a read, or no rule asked).
def approval_ref_for(context: Any, tool_name: str, payload: Any) -> dict[str, str]:
    refs = getattr(context, "approval_refs", None)
    if not isinstance(refs, dict):
        return {}
    return refs.pop(enforced_approval_mark(tool_name, payload), {}) or {}
