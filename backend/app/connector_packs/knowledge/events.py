from __future__ import annotations

from typing import Any

from app.services.connector_watcher_source_events import actor_name, collect_work_item_keys
from app.services.connector_watcher_values import without_empty_values
from app.services.secure_work.work_item_values import (
    blank_to_none,
    parse_datetime,
)


def normalize(payload: dict[str, Any], *, watcher_scope: dict[str, Any]) -> dict[str, Any]:
    action = _source_action(payload, default="document.updated")
    key = blank_to_none(payload.get("key") or payload.get("knowledge_key"))
    category = blank_to_none(payload.get("category"))
    source = blank_to_none(payload.get("source") or payload.get("canonical_source"))
    title = blank_to_none(payload.get("title") or payload.get("name") or key)
    work_item_keys = collect_work_item_keys(payload, title, key, source)
    normalized = without_empty_values(
        {
            "action": action,
            "document": without_empty_values(
                {
                    "id": blank_to_none(payload.get("knowledge_id") or payload.get("id")),
                    "key": key,
                    "category": category,
                    "title": title,
                    "source": source,
                    "layer": payload.get("knowledge_layer"),
                }
            ),
            "work_item_keys": work_item_keys,
            "source_evidence_stale": True,
            "requires_replan": action in {"document.updated", "document.deleted", "metadata.changed"},
        }
    )
    scope = {
        **watcher_scope,
        **without_empty_values({"knowledge_key": key, "category": category, "work_item_keys": work_item_keys}),
    }
    return {
        "event_type": f"knowledge.{action}",
        "external_id": blank_to_none(payload.get("external_id") or key or payload.get("id")),
        "actor": actor_name(payload.get("actor") or payload.get("user") or payload.get("updated_by")),
        "occurred_at": parse_datetime(
            payload.get("occurred_at") or payload.get("timestamp") or payload.get("updated_at")
        ),
        "scope": scope,
        "normalized": {"knowledge": normalized},
    }


def _source_action(payload: dict[str, Any], *, default: str) -> str:
    explicit = blank_to_none(payload.get("knowledge_action") or payload.get("action"))
    if explicit:
        return str(explicit).replace(":", ".").replace("_", ".").lower()
    event_type = str(payload.get("event_type") or payload.get("type") or "").lower()
    if "added" in event_type or "created" in event_type:
        return "document.added"
    if "deleted" in event_type or "removed" in event_type:
        return "document.deleted"
    if "metadata" in event_type:
        return "metadata.changed"
    return default
