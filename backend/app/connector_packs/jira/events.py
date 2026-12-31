from __future__ import annotations

from typing import Any

from app.services.connector_watcher_source_events import actor_name, unique_keys
from app.services.connector_watcher_values import without_empty_values
from app.services.secure_work.work_item_values import (
    blank_to_none,
    list_value,
    name_value,
    object_value,
    parse_datetime,
    string_list,
)


def normalize(payload: dict[str, Any], *, watcher_scope: dict[str, Any]) -> dict[str, Any]:
    issue = object_value(payload.get("issue"))
    fields = object_value(issue.get("fields"))
    changelog = object_value(payload.get("changelog"))
    changed_fields = _changed_fields(payload, changelog)
    comment = object_value(payload.get("comment"))
    issue_key = blank_to_none(payload.get("issue_key") or issue.get("key") or fields.get("key"))
    action = _jira_action(payload, changed_fields=changed_fields, comment=comment)
    status = name_value(payload.get("status") or issue.get("status") or fields.get("status"))
    assignee = actor_name(payload.get("assignee") or issue.get("assignee") or fields.get("assignee"))
    labels = string_list(payload.get("labels") or issue.get("labels") or fields.get("labels"))
    fix_versions = _named_list(payload.get("fix_versions") or issue.get("fix_versions") or fields.get("fixVersions"))
    sprint = object_value(payload.get("sprint") or issue.get("sprint") or fields.get("sprint"))
    work_item_keys = unique_keys([issue_key] if issue_key else [])
    normalized = without_empty_values(
        {
            "action": action,
            "issue": without_empty_values(
                {
                    "id": blank_to_none(payload.get("issue_id") or issue.get("id")),
                    "key": issue_key,
                    "url": blank_to_none(payload.get("issue_url") or issue.get("self")),
                    "summary": payload.get("summary") or fields.get("summary"),
                    "status": status,
                    "assignee": assignee,
                    "labels": labels,
                    "fix_versions": fix_versions,
                    "sprint": sprint,
                }
            ),
            "comment": without_empty_values(
                {
                    "id": blank_to_none(comment.get("id")),
                    "body": comment.get("body") or comment.get("text"),
                    "author": actor_name(comment.get("author") or payload.get("actor") or payload.get("user")),
                }
            ),
            "changed_fields": changed_fields,
            "work_item_keys": work_item_keys,
            "source_evidence_stale": True,
            "requires_replan": action in {"issue.status_changed", "issue.fix_version_changed", "issue.sprint_changed"},
        }
    )
    scope = {
        **watcher_scope,
        **without_empty_values({"jira_project_key": _project_key(issue, fields), "work_item_keys": work_item_keys}),
    }
    return {
        "event_type": f"jira.{action}",
        "external_id": blank_to_none(payload.get("external_id") or issue_key or issue.get("id")),
        "actor": actor_name(payload.get("actor") or payload.get("user") or payload.get("author")),
        "occurred_at": parse_datetime(payload.get("occurred_at") or payload.get("timestamp") or issue.get("updated")),
        "scope": scope,
        "normalized": {"jira": normalized},
    }


def _jira_action(payload: dict[str, Any], *, changed_fields: list[str], comment: dict[str, Any]) -> str:
    explicit = blank_to_none(payload.get("jira_action") or payload.get("action"))
    if explicit:
        return str(explicit).replace(":", ".").replace("_", ".").lower()
    event_name = str(payload.get("webhookEvent") or payload.get("issue_event_type_name") or "").lower()
    if comment or "comment" in event_name:
        return "issue.comment_added"
    if "status" in changed_fields:
        return "issue.status_changed"
    if "fixversion" in changed_fields or "fixversions" in changed_fields:
        return "issue.fix_version_changed"
    if "sprint" in changed_fields:
        return "issue.sprint_changed"
    if "assignee" in changed_fields:
        return "issue.assignee_changed"
    if "labels" in changed_fields:
        return "issue.labels_changed"
    return "issue.updated"


def _changed_fields(payload: dict[str, Any], changelog: dict[str, Any]) -> list[str]:
    explicit = string_list(payload.get("changed_fields"))
    if explicit:
        return [field.lower() for field in explicit]
    items = list_value(changelog.get("items"))
    return [str(item.get("field") or "").lower() for item in items if isinstance(item, dict) and item.get("field")]


def _project_key(issue: dict[str, Any], fields: dict[str, Any]) -> str | None:
    project = object_value(issue.get("project") or fields.get("project"))
    return blank_to_none(project.get("key"))


def _named_list(value: Any) -> list[str]:
    return [normalized for item in list_value(value) if (normalized := name_value(item))]
