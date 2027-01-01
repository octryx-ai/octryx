from __future__ import annotations

from typing import Any

from app.services.connector_watcher_source_events import actor_name, collect_work_item_keys
from app.services.connector_watcher_values import without_empty_values
from app.services.secure_work.work_item_values import (
    blank_to_none,
    object_value,
    parse_datetime,
)


def normalize(payload: dict[str, Any], *, watcher_scope: dict[str, Any]) -> dict[str, Any]:
    page = object_value(payload.get("page") or payload.get("content"))
    space = object_value(page.get("space"))
    action = _source_action(payload, default="page.updated")
    title = blank_to_none(payload.get("title") or page.get("title"))
    page_id = blank_to_none(payload.get("page_id") or page.get("id"))
    space_key = blank_to_none(payload.get("space_key") or space.get("key"))
    work_item_keys = collect_work_item_keys(payload, title, page.get("body"), payload.get("comment"))
    normalized = without_empty_values(
        {
            "action": action,
            "page": without_empty_values(
                {
                    "id": page_id,
                    "title": title,
                    "space_key": space_key,
                    "version": payload.get("version") or object_value(page.get("version")).get("number"),
                    "url": blank_to_none(payload.get("url") or page.get("url") or page.get("_links", {}).get("webui")),
                }
            ),
            "comment": payload.get("comment"),
            "work_item_keys": work_item_keys,
            "source_evidence_stale": True,
            "requires_replan": action in {"page.updated", "page.deleted", "page.moved"},
        }
    )
    scope = {
        **watcher_scope,
        **without_empty_values({"space_key": space_key, "page_id": page_id, "work_item_keys": work_item_keys}),
    }
    return {
        "event_type": f"confluence.{action}",
        "external_id": blank_to_none(payload.get("external_id") or page_id),
        "actor": actor_name(payload.get("actor") or payload.get("user") or page.get("updated_by")),
        "occurred_at": parse_datetime(
            payload.get("occurred_at") or payload.get("timestamp") or payload.get("updated_at")
        ),
        "scope": scope,
        "normalized": {"confluence": normalized},
    }


def _source_action(payload: dict[str, Any], *, default: str) -> str:
    explicit = blank_to_none(payload.get("confluence_action") or payload.get("action"))
    if explicit:
        return str(explicit).replace(":", ".").replace("_", ".").lower()
    event_type = str(payload.get("event_type") or payload.get("type") or "").lower()
    if "created" in event_type:
        return "page.created"
    if "comment" in event_type:
        return "page.commented"
    if "moved" in event_type:
        return "page.moved"
    if "deleted" in event_type or "removed" in event_type:
        return "page.deleted"
    return default
