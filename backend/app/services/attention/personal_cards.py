"""The cards of a personal queue: their fields, their order and which of several cards for one run or item shows."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from ...time_utils import ensure_utc

_RANK = {"decision": 0, "paused": 1, "overdue": 2, "due_soon": 3, "running": 4, "assigned": 5, "responsible": 6}


def iso(value: datetime | None) -> str | None:
    return ensure_utc(value).isoformat() if value is not None else None


def card(key: str, kind: str, title: str | None, *, href: str, reason: str | None = None,
         updated: datetime | None = None, due: str | None = None, step: str | None = None,
         ticket: str | None = None) -> dict[str, Any]:
    return {"id": key, "kind": kind, "title": str(title or ticket or "Untitled")[:220], "reason": reason or kind,
            "href": href, "updated_at": iso(updated), "due_at": due, "step": step or None, "ticket": ticket}


def priority(entry: dict[str, Any]) -> tuple[int, str]:
    # A date-only obligation is due through the day, after timed obligations on that day.
    due = entry["due_at"]
    if due and len(due) == 10:
        due += "T24"
    return _RANK[entry["reason"]], due or "~"


def decision_key(entry: dict[str, Any]) -> str:
    return priority(entry)[1] + "|" + entry["id"]


def deduplicated(entries: list[tuple]) -> list[dict[str, Any]]:
    # One card per run, the decision first; a task or a second run gives way to a card of the same Work item, but two
    # runs of one item that both need a decision both show.
    runs: set[str] = set()
    items: set[str] = set()
    kept = []
    for shown, run_id, item_id in sorted(entries, key=lambda entry: (
            entry[0]["kind"] == "task", priority(entry[0]))):
        if run_id in runs or (shown["kind"] != "decision" and item_id in items):
            continue
        runs.update({run_id} - {None})
        items.update({item_id} - {None})
        kept.append(shown)
    return kept


__all__ = ["card", "decision_key", "deduplicated", "iso", "priority"]
