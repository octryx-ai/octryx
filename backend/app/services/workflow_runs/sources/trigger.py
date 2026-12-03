"""The built-in source "trigger": the changes that started this run, as items. Always connected; a run that no change
started is refused, never answered with nothing."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ..states import CONTEXT_TRIGGER, TRIGGER_EVENTS
from .contract import SourceContractError, SourceRequest

TRIGGER_SOURCE = "trigger"
ALWAYS_BOUND = frozenset({TRIGGER_SOURCE})
TITLE = "The change that started this flow"
LISTS = ("the change (or changes, after a quiet window) that started this run: the Work item, request, mail or "
         "other item it is about. Only for a flow that starts on a change (its When)")


def _item(event: dict[str, Any]) -> dict[str, Any]:
    # A flow publishes what its author can read: a change read with the author's access is shown in the brief and the
    # post like any other Gather of that source would show it.
    data = dict(event.get("data") or {}) if isinstance(event.get("data"), dict) else {}
    subject = dict(event.get("subject") or {}) if isinstance(event.get("subject"), dict) else {}
    return {"id": data.get("id") or subject.get("id") or event.get("id"),
            "title": data.get("title") or event.get("type"), "kind": data.get("kind") or subject.get("kind"),
            "status": data.get("status"), "assignee": data.get("assignee"), "customer": data.get("customer"),
            "link": data.get("link"), "created_at": data.get("created_at"),
            "updated_at": data.get("updated_at") or event.get("occurred_at"),
            "external": event.get("external") is True or data.get("external") is True,
            "raw": {"type": event.get("type"), "source": event.get("source"), "previous": data.get("previous")}}


async def trigger_items(_db: AsyncSession, request: SourceRequest) -> dict[str, Any]:
    if request.run is None:
        raise SourceContractError("source_needs_run", "The trigger source is read by the run a change started.")
    context = dict(request.run.context or {})
    if context.get(CONTEXT_TRIGGER) != "event":
        raise SourceContractError("source_needs_trigger", "No change started this run (by hand or on a schedule), "
                                                          "so there is nothing to read from the trigger source.")
    events = context.get(TRIGGER_EVENTS) or []
    items = [_item(event) for event in events if isinstance(event, dict)]
    return {"items": items[:request.query["limit"]], "next_cursor": None}


__all__ = ["ALWAYS_BOUND", "LISTS", "TITLE", "TRIGGER_SOURCE", "trigger_items"]
