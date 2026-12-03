"""The code-map delta a device sends with a phase's change, checked field by field before the run keeps it for the
review: only the kinds and fields the launcher's delta has, with their types; anything else drops the whole delta."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

DELTA_KEY = "code_map_delta"
# The launcher's bound (``review_map_delta.MAX_DELTA_BYTES``); a larger delta is not kept, never cut here.
MAX_DELTA_BYTES = 65_536
MAX_REASON = 60
MAX_DETAIL = 200
MAX_FIELD_CHARS = 1_000

Check = Callable[[Any], bool]


def _text(value: Any) -> bool:
    return isinstance(value, str)


def _maybe_text(value: Any) -> bool:
    return value is None or isinstance(value, str)


def _flag(value: Any) -> bool:
    return isinstance(value, bool)


def _maybe_int(value: Any) -> bool:
    return value is None or type(value) is int


def _names(value: Any) -> bool:
    return isinstance(value, list) and all(isinstance(item, str) for item in value)


def _guard(value: Any) -> bool:
    return isinstance(value, dict) and set(value) <= {"via", "kind", "symbol", "unknown"} and \
        all(_maybe_text(item) for item in value.values())


ROUTE = {"route": _text, "path_known": _flag, "handler": _text}
CALL = {**ROUTE, "resolution": _text, "text": _maybe_text, "line": _maybe_int, "callee": _text,
        "candidates": _names}
GUARD = {**ROUTE, "base_handler": _text, "guard": _guard, "entry": _guard}
FIELDS: dict[str, dict[str, Check]] = {
    "route_guard_removed": GUARD, "route_guard_added": GUARD,
    "route_handler_call_removed": CALL, "route_handler_call_added": CALL,
    "route_changed": {"handler": _text, "old": _text, "new": _text, "path_known": _flag},
    "route_removed": ROUTE, "route_added": ROUTE,
    "caller_outside_change": {"symbol": _text, "caller": _text, "caller_file": _text, "resolution": _text,
                              "line": _maybe_int, "old_signature_hash": _maybe_text,
                              "new_signature_hash": _maybe_text, "removed": _flag},
    "untested_change": {"symbol": _text},
    "reaching_test": {"symbol": _text, "test": _text, "sources": _names},
    "reaching_test_not_run": {"test": _text, "symbols": _names},
    "file_not_parsed": {"path": _text, "parse": _text},
}
CUT = {"kind": _text, "total": lambda value: type(value) is int, "kept": lambda value: type(value) is int,
       "rule": _text}


def _capped(value: Any) -> Any:
    if isinstance(value, str):
        return value[:MAX_FIELD_CHARS]
    if isinstance(value, list):
        return [_capped(item) for item in value]
    if isinstance(value, dict):
        return {key: _capped(item) for key, item in value.items()}
    return value


def _fact(fact: Any) -> dict[str, Any] | None:
    if not isinstance(fact, dict) or not isinstance(fact.get("kind"), str):
        return None
    allowed = FIELDS.get(fact["kind"])
    fields = {key: value for key, value in fact.items() if key != "kind"}
    if allowed is None or not set(fields) <= set(allowed):
        return None
    if not all(allowed[key](value) for key, value in fields.items()):
        return None
    return _capped(fact)


def _cut(entry: Any) -> dict[str, Any] | None:
    if not isinstance(entry, dict) or set(entry) != set(CUT) or not all(CUT[key](entry[key]) for key in CUT):
        return None
    return _capped(entry)


def _skipped(value: dict[str, Any]) -> dict[str, Any] | None:
    reason = value.get("reason")
    if value.get("state") != "skipped" or not isinstance(reason, str) or not reason:
        return None
    detail = value.get("detail")
    return {"state": "skipped", "reason": reason[:MAX_REASON],
            **({"detail": detail[:MAX_DETAIL]} if isinstance(detail, str) and detail else {})}


def _facts(value: dict[str, Any]) -> dict[str, Any] | None:
    version, facts, cut = value.get("schema_version"), value.get("facts"), value.get("cut", [])
    if type(version) is not int or not isinstance(facts, list) or not isinstance(cut, list):
        return None
    kept_facts, kept_cut = [_fact(fact) for fact in facts], [_cut(entry) for entry in cut]
    if None in kept_facts or None in kept_cut:
        return None
    return {"schema_version": version, "facts": kept_facts, "cut": kept_cut,
            "inputs_cut": value.get("inputs_cut") is True}


def accepted_delta(value: Any) -> dict[str, Any] | None:
    # Only the two shapes the launcher sends; anything else is dropped, never repaired.
    if not isinstance(value, dict):
        return None
    try:
        size = len(json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
    except (TypeError, ValueError):
        return None
    if size > MAX_DELTA_BYTES:
        return None
    return _skipped(value) if "state" in value else _facts(value)


__all__ = ["DELTA_KEY", "FIELDS", "MAX_DELTA_BYTES", "accepted_delta"]
