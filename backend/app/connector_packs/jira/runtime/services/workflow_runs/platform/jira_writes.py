"""How a run's Jira writes are named, referenced and found again (``external_writes``)."""

from __future__ import annotations

from typing import Any

from ....models import WorkflowRun
from .dispatch import ToolOutcome
from .external_writes import (
    COMMENT_PREFIX,
    FOLLOW_UP_SLOT,
    ROUND_PREFIX,
    TICKET_SLOT,
    Lookup,
    link_slot,
    with_reference,
)


def issue_slot(*, follow_up: bool) -> str:
    # A run has one ticket and one follow-up issue, whatever parameters a retry asks with.
    return FOLLOW_UP_SLOT if follow_up else TICKET_SLOT


def comment_slot(run: WorkflowRun, source: str, *, round_edge: str | None = None) -> str:
    # Named by the step, never by its text: a retry may render other words for the same comment. A retry takes no
    # loop, so the rounds taken so far tell a later pass from it.
    rounds = sum(int(dict(counter or {}).get("used") or 0) for counter in dict(run.loop_counters or {}).values())
    where = f"{run.ticket_key}:{run.current_node_id}:{source}:{rounds}"
    return f"{ROUND_PREFIX}{round_edge}:{where}" if round_edge else f"{COMMENT_PREFIX}{where}"


def _quoted(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"')


def _hits(outcome: ToolOutcome) -> list[str] | None:
    results = outcome.result.get("results")
    if not outcome.ok or not isinstance(results, list):
        return None
    return [str(item["ticket_id"]) for item in results if isinstance(item, dict) and item.get("ticket_id")]


def issue_lookup(search: Any) -> Lookup:
    async def lookup(ref: str) -> dict[str, Any] | None:
        hits = _hits(await search(f'labels = "{_quoted(ref)}"'))
        if hits is None:
            return None
        return {"ticket_id": hits[0]} if hits else {}

    return lookup


def comment_lookup(search: Any, ticket: str, *, text: str | None = None) -> Lookup:
    async def lookup(ref: str) -> dict[str, Any] | None:
        # The inner quotes make it an exact phrase of Jira's text search.
        phrase = _quoted(f'"{text or ref}"')
        hits = _hits(await search(f'key = "{_quoted(ticket)}" AND comment ~ "{phrase}"'))
        if hits is None:
            return None
        return {"ticket_id": ticket} if ticket in hits else {}

    return lookup


__all__ = ["COMMENT_PREFIX", "FOLLOW_UP_SLOT", "TICKET_SLOT", "comment_lookup", "comment_slot", "issue_lookup",
           "issue_slot", "link_slot", "with_reference"]
