"""What a Work item shows besides its columns, read from its stored data whatever its source."""

from __future__ import annotations

from typing import Any

from ...models.runtime.work_persistence_compat import PREVIEW_KEY, UPDATED_AT_KEY, WRITES_KEY
from .public_aliases import aliased
from .work_item_values import list_value, object_value


def _sprint(value: Any) -> dict[str, Any] | None:
    sprint = object_value(value)
    if not sprint or not (sprint.get("name") or sprint.get("id")):
        return None
    return {key: sprint.get(key) for key in ("id", "name", "state", "goal")}


def _board(value: Any) -> dict[str, Any] | None:
    board = object_value(value)
    if not board or not (board.get("name") or board.get("id")):
        return None
    return {"id": board.get("id"), "name": board.get("name")}


def work_item_detail_fields(row: Any) -> dict[str, Any]:
    source = object_value(row.source_fields_json)
    people = object_value(source.get("people"))
    displays = {person["id"]: person.get("display") for person in list_value(people.get("watchers"))
                if isinstance(person, dict) and person.get("id")}
    mapping = object_value(source.get("status_mapping"))
    return {
        "assignee_display": object_value(people.get("assignee")).get("display"),
        "reporter_display": object_value(people.get("reporter")).get("display"),
        "watchers_display": [{"id": watcher, "display": displays.get(watcher)} for watcher in row.watchers_json or []],
        "comments": [comment for comment in list_value(source.get("comments")) if isinstance(comment, dict)],
        "comments_total": source.get("comments_total") if isinstance(source.get("comments_total"), int) else None,
        "sprint": _sprint(row.sprint_json),
        "board": _board(row.board_json),
        "status_mapping": {"source": mapping.get("source"), "category": mapping.get("category")},
    }


def source_sync_preview(preview: Any) -> dict[str, Any]:
    # Stored previews keep their former key; readers of any source get a neutral one.
    neutral = object_value(preview)
    if WRITES_KEY in neutral:
        neutral["will_mutate_source"] = bool(neutral.pop(WRITES_KEY))
    return neutral


def preview_fields(stored: Any) -> dict[str, Any]:
    return {"source_sync_preview": source_sync_preview(stored), **aliased("PREVIEW_ALIAS", dict(stored or {}))}


def applied_preview(serialized: dict[str, Any]) -> dict[str, Any]:
    # The stored form of a serialized transition preview, whether or not a provider contributes its alias.
    if PREVIEW_KEY in serialized:
        return dict(serialized[PREVIEW_KEY] or {})
    stored = object_value(serialized.get("source_sync_preview"))
    if "will_mutate_source" in stored:
        stored[WRITES_KEY] = stored.pop("will_mutate_source")
    return stored


def conflict_fields(stored: Any) -> dict[str, Any]:
    fields = dict(stored or {})
    if UPDATED_AT_KEY in fields:
        fields.setdefault("source_updated_at", fields.pop(UPDATED_AT_KEY))
    if "source_updated_at" in fields:
        fields.update(aliased("UPDATED_AT_ALIAS", fields["source_updated_at"]))
    return fields


__all__ = ["applied_preview", "conflict_fields", "preview_fields", "source_sync_preview", "work_item_detail_fields"]
