from __future__ import annotations

from typing import Any

from ..work_item_filters import intersects, matches_optional_list, matches_optional_set
from ..work_item_values import name_value, object_value, string_list
from .jira_values import project_key, user_value

JIRA_SYNC_FILTER_KEYS = {
    "project_keys",
    "board_ids",
    "sprint_ids",
    "sprint_states",
    "labels_include",
    "labels_exclude",
    "components_include",
    "components_exclude",
    "issue_types",
    "statuses",
    "assignees",
    "teams",
    "fix_versions",
    "jql",
}


def normalize_jira_sync_filters(filters: dict[str, Any]) -> dict[str, Any]:
    normalized: dict[str, Any] = {}
    for key in JIRA_SYNC_FILTER_KEYS:
        value = filters.get(key)
        if key == "jql":
            text = str(value or "").strip()
            if text:
                normalized[key] = text
            continue
        values = string_list(value)
        if values:
            normalized[key] = values
    return normalized


def build_jira_query_preview(filters: dict[str, Any]) -> str:
    jql = str(filters.get("jql") or "").strip()
    if jql:
        return jql
    clauses: list[str] = []
    _append_in_clause(clauses, "project", filters.get("project_keys"))
    _append_in_clause(clauses, "labels", filters.get("labels_include"))
    _append_not_in_clause(clauses, "labels", filters.get("labels_exclude"))
    _append_in_clause(clauses, "component", filters.get("components_include"))
    _append_not_in_clause(clauses, "component", filters.get("components_exclude"))
    _append_in_clause(clauses, "issuetype", filters.get("issue_types"))
    _append_in_clause(clauses, "status", filters.get("statuses"))
    _append_in_clause(clauses, "assignee", filters.get("assignees"))
    _append_in_clause(clauses, "fixVersion", filters.get("fix_versions"))
    _append_in_clause(clauses, "sprint", filters.get("sprint_ids"))
    _append_in_clause(clauses, "sprintState", filters.get("sprint_states"))
    _append_in_clause(clauses, "team", filters.get("teams"))
    return " AND ".join(clauses) + (" ORDER BY updated DESC" if clauses else "ORDER BY updated DESC")


def issue_matches_filters(issue: dict[str, Any], filters: dict[str, Any]) -> bool:
    fields = issue.get("fields") if isinstance(issue.get("fields"), dict) else {}
    if not matches_optional_set(project_key(issue, fields), filters.get("project_keys")):
        return False
    if not matches_optional_set(name_value(issue.get("status") or fields.get("status")), filters.get("statuses")):
        return False
    if not matches_optional_set(
        name_value(issue.get("issue_type") or fields.get("issuetype")),
        filters.get("issue_types"),
    ):
        return False
    if not matches_optional_set(user_value(issue.get("assignee") or fields.get("assignee")), filters.get("assignees")):
        return False

    labels = string_list(issue.get("labels") or fields.get("labels"))
    if not matches_optional_list(labels, filters.get("labels_include")):
        return False
    if intersects(labels, filters.get("labels_exclude")):
        return False

    components = _named_list(issue.get("components") or fields.get("components"))
    if not matches_optional_list(components, filters.get("components_include")):
        return False
    if intersects(components, filters.get("components_exclude")):
        return False

    fix_versions = _named_list(issue.get("fix_versions") or fields.get("fixVersions"))
    if not matches_optional_list(fix_versions, filters.get("fix_versions")):
        return False

    sprint = object_value(issue.get("sprint") or fields.get("sprint"))
    if not matches_optional_set(sprint.get("id"), filters.get("sprint_ids")):
        return False
    if not matches_optional_set(sprint.get("state"), filters.get("sprint_states")):
        return False

    board = object_value(issue.get("board") or fields.get("board"))
    if not matches_optional_set(board.get("id"), filters.get("board_ids")):
        return False

    team = issue.get("team") or fields.get("team")
    return matches_optional_set(name_value(team), filters.get("teams"))


def _append_in_clause(clauses: list[str], field: str, values: Any) -> None:
    items = string_list(values)
    if items:
        clauses.append(f"{field} in ({', '.join(_jql_quote(item) for item in items)})")


def _append_not_in_clause(clauses: list[str], field: str, values: Any) -> None:
    items = string_list(values)
    if items:
        clauses.append(f"{field} not in ({', '.join(_jql_quote(item) for item in items)})")


def _jql_quote(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def _named_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [normalized for item in value if (normalized := name_value(item))]
