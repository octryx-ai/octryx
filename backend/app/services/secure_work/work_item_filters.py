"""Filter matching shared by every Work source, and the JSON filters of the Work item list."""

from __future__ import annotations

from typing import Any

from .work_item_values import object_value, string_list


def matches_optional_set(value: Any, allowed: Any) -> bool:
    allowed_values = {item.lower() for item in string_list(allowed)}
    if not allowed_values:
        return True
    normalized = str(value or "").strip().lower()
    return normalized in allowed_values


def matches_optional_list(values: list[Any], required: Any) -> bool:
    required_values = {item.lower() for item in string_list(required)}
    if not required_values:
        return True
    normalized_values = {str(value or "").strip().lower() for value in values if str(value or "").strip()}
    return bool(normalized_values & required_values)


def intersects(values: list[Any], blocked: Any) -> bool:
    blocked_values = {item.lower() for item in string_list(blocked)}
    normalized_values = {str(value or "").strip().lower() for value in values if str(value or "").strip()}
    return bool(blocked_values & normalized_values)


def work_item_matches_json_filters(
    row: Any,  # a WorkItem row
    *,
    labels: list[str] | None,
    fix_versions: list[str] | None,
    sprint_ids: list[str] | None,
    sprint_names: list[str] | None,
) -> bool:
    if not _matches_any(row.labels_json or [], labels):
        return False
    if not _matches_any(row.fix_versions_json or [], fix_versions):
        return False
    sprint = object_value(row.sprint_json)
    if not _matches_sprint(sprint, sprint_ids=sprint_ids, sprint_names=sprint_names):
        return False
    return True


def _matches_any(values: Any, requested: list[str] | None) -> bool:
    requested_values = {value.lower() for value in string_list(requested)}
    if not requested_values:
        return True
    current_values = {value.lower() for value in string_list(values)}
    return bool(current_values & requested_values)


def _matches_sprint(
    sprint: dict[str, Any],
    *,
    sprint_ids: list[str] | None,
    sprint_names: list[str] | None,
) -> bool:
    allowed_ids = {value.lower() for value in string_list(sprint_ids)}
    allowed_names = {value.lower() for value in string_list(sprint_names)}
    if not allowed_ids and not allowed_names:
        return True
    sprints = [sprint]
    sprints.extend(item for item in sprint.get("all", []) if isinstance(item, dict))
    for item in sprints:
        sprint_id = str(item.get("id") or "").strip().lower()
        sprint_name = str(item.get("name") or "").strip().lower()
        if allowed_ids and sprint_id in allowed_ids:
            return True
        if allowed_names and sprint_name in allowed_names:
            return True
    return False


__all__ = [
    "intersects",
    "matches_optional_list",
    "matches_optional_set",
    "work_item_matches_json_filters",
]
