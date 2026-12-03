"""A flow's "who does what": the run's gathered items grouped by assignee and parent when the block runs, and by
requester when it is read, without a model; requester names are never stored again and a post names none."""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ....models import WorkflowRun
from ..graph import SUCCEEDED, PhasedNode
from ..platform.dispatch import ToolOutcome
from .gather import gathered_view

TEAM_VIEW_KEY = "who_does_what"
STORED_GROUPINGS = (("assignee", "by_assignee"), ("parent", "by_parent"))
MAX_GROUPS = 20
MAX_ITEMS_PER_GROUP = 10
# Well below a Teams message's limit, so the brief above it always goes through.
MAX_POSTED_BYTES = 8_000
UNASSIGNED = "Not assigned"
_MARKDOWN = re.compile(r"([\\`*_\[\]()#|<>!~])")


def _items(run: WorkflowRun) -> list[dict[str, Any]]:
    seen: dict[str, dict[str, Any]] = {}
    for entry in gathered_view(run).values():
        for item in entry.get("items") or []:
            seen.setdefault(f"{entry.get('source')}:{item.get('id')}", item)
    return list(seen.values())


def _groups(items: list[dict[str, Any]], field: str) -> list[dict[str, Any]]:
    grouped: dict[tuple[str, bool], list[dict[str, Any]]] = {}
    for item in items:
        label = str(item.get(field) or "").strip()
        if label or field == "assignee":
            grouped.setdefault((label, not label), []).append(item)
    rows = [{"label": label or UNASSIGNED, "unassigned": unassigned, "count": len(members),
             "external": any(member.get("external") for member in members),
             "items": [{key: member.get(key) for key in ("id", "title", "status", "link")}
                       for member in members[:MAX_ITEMS_PER_GROUP]]}
            for (label, unassigned), members in grouped.items()]
    return sorted(rows, key=lambda row: (-row["count"], row["label"].lower()))[:MAX_GROUPS]


async def who_does_what(db: AsyncSession, run: WorkflowRun, params: dict[str, Any],
                        node: PhasedNode | None) -> tuple[ToolOutcome, str]:
    del db, params
    items = _items(run)
    view = {"items": len(items), **{key: _groups(items, field) for field, key in STORED_GROUPINGS}}
    step = node.id if node is not None else TEAM_VIEW_KEY
    run.context = {**dict(run.context or {}),
                   TEAM_VIEW_KEY: {**dict(dict(run.context or {}).get(TEAM_VIEW_KEY) or {}), step: view}}
    return ToolOutcome(SUCCEEDED, {"items": len(items)}, ""), SUCCEEDED


def team_view(run: WorkflowRun) -> dict[str, Any] | None:
    views = list(dict(dict(run.context or {}).get(TEAM_VIEW_KEY) or {}).values())
    if not views:
        return None
    return {**dict(views[-1]), "by_requester": _groups(_items(run), "customer")}


def escaped_markdown(text: Any) -> str:
    return _MARKDOWN.sub(r"\\\1", str(text))


def _links(row: dict[str, Any]) -> str:
    shown = [f"[{escaped_markdown(item['id'])}]({item['link']})" if item.get("link") else escaped_markdown(item["id"])
             for item in row["items"]]
    more = row["count"] - len(row["items"])
    return ", ".join(shown) + (f" and {more} more" if more > 0 else "")


def posted_section(run: WorkflowRun) -> str:
    view = team_view(run)
    if not view or not view.get("items"):
        return ""
    lines = [f"- {escaped_markdown(row['label'])}: {row['count']} ({_links(row)})"
             for row in view.get("by_assignee") or []]
    requesters = view.get("by_requester") or []
    if requesters:
        lines.append(f"- Requests from {len(requesters)} requester(s): "
                     + "; ".join(_links(row) for row in requesters))
    lines += [f"- Under {escaped_markdown(row['label'])}: {row['count']} ({_links(row)})"
              for row in view.get("by_parent") or []]
    kept, size = ["**Who does what**"], 0
    for index, line in enumerate(lines):
        if size + len(line.encode()) > MAX_POSTED_BYTES:
            kept.append(f"… and {len(lines) - index} more lines on the brief page.")
            break
        kept.append(line)
        size += len(line.encode())
    return "\n".join(kept)


__all__ = ["TEAM_VIEW_KEY", "escaped_markdown", "posted_section", "team_view", "who_does_what"]
