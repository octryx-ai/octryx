"""Nesting and grouping of chat thread rows."""

from dataclasses import dataclass
from typing import Any

from ._thread_order import thread_row_sort_key

__all__ = ["ChatThreadGroupingResult", "build_chat_thread_groups"]


@dataclass(slots=True)
class ChatThreadGroupingResult:
    active_chat_groups: list[dict[str, Any]]
    top_level_active_rows: list[dict[str, Any]]


def _sort_subthread_rows(rows: list[dict]) -> list[dict]:
    sorted_rows = sorted(rows, key=thread_row_sort_key, reverse=True)
    for row in sorted_rows:
        row["sub_threads"] = _sort_subthread_rows(list(row.get("sub_threads") or []))
        row["sub_thread_count"] = len(row["sub_threads"])
    return sorted_rows


def _propagate_terminal_status_to_descendants(row: dict) -> None:
    parent_status = str(row.get("status") or "").strip().lower()
    if parent_status in {"error", "completed", "stopped"}:
        for child in row.get("sub_threads") or []:
            if str(child.get("status") or "").strip().lower() == "active":
                child["status"] = row["status"]
                if row.get("stop_reason") and not child.get("stop_reason"):
                    child["stop_reason"] = row["stop_reason"]
            _propagate_terminal_status_to_descendants(child)
        return
    for child in row.get("sub_threads") or []:
        _propagate_terminal_status_to_descendants(child)


def build_chat_thread_groups(
    *,
    active_session_rows: list[dict[str, Any]],
    archived_session_rows: list[dict[str, Any]],
) -> ChatThreadGroupingResult:
    active_session_rows_by_id = {row["id"]: row for row in active_session_rows}
    top_level_active_rows: list[dict[str, Any]] = []
    for row in active_session_rows:
        parent_session_id = str(row.get("parent_session_id") or "").strip()
        if parent_session_id and parent_session_id in active_session_rows_by_id:
            active_session_rows_by_id[parent_session_id]["sub_threads"].append(row)
            continue
        top_level_active_rows.append(row)

    for row in active_session_rows_by_id.values():
        row["sub_threads"] = _sort_subthread_rows(list(row.get("sub_threads") or []))
        row["sub_thread_count"] = len(row["sub_threads"])

    for row in top_level_active_rows:
        _propagate_terminal_status_to_descendants(row)

    active_chat_groups = _group_by_project(top_level_active_rows)
    thread_counter = 1
    for group in active_chat_groups:
        for row in group["sessions"]:
            row["thread_number"] = thread_counter
            thread_counter += 1
    for row in archived_session_rows:
        row["thread_number"] = thread_counter
        thread_counter += 1

    return ChatThreadGroupingResult(
        active_chat_groups=active_chat_groups,
        top_level_active_rows=top_level_active_rows,
    )


def _group_by_project(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        project_id = str(row.get("project_id") or "").strip()
        project_name = str(row.get("project_name") or "").strip()
        group_key = project_id or ("" if project_name.lower() == "no project" else project_name)
        grouped.setdefault(group_key, []).append(row)
    return [
        {
            "project_id": project_id,
            "project_name": group_rows[0].get("project_name") or "No project",
            "sessions": sorted(group_rows, key=thread_row_sort_key, reverse=True),
        }
        for project_id, group_rows in grouped.items()
    ]
