"""Readers of the shapes only a Jira issue has."""

from __future__ import annotations

from typing import Any

from ..work_item_values import blank_to_none, list_value


def user_value(value: Any) -> str | None:
    if isinstance(value, dict):
        return blank_to_none(
            value.get("accountId")
            or value.get("name")
            or value.get("key")
            or value.get("emailAddress")
            or value.get("displayName")
        )
    return blank_to_none(value)


def project_key(issue: dict[str, Any], fields: dict[str, Any]) -> str | None:
    explicit = issue.get("project_key") or fields.get("project_key")
    if explicit:
        return blank_to_none(explicit)
    project = issue.get("project") or fields.get("project")
    if isinstance(project, dict):
        return blank_to_none(project.get("key") or project.get("name") or project.get("id"))
    return blank_to_none(project)


def parent_key(issue: dict[str, Any], fields: dict[str, Any]) -> str | None:
    parent = issue.get("parent") or fields.get("parent")
    if isinstance(parent, dict):
        return blank_to_none(parent.get("key") or parent.get("id"))
    return blank_to_none(issue.get("parent_key") or fields.get("parent_key") or parent)


def watchers(value: Any) -> list[str]:
    if isinstance(value, dict):
        raw = value.get("watchers") or value.get("items") or value.get("values")
    else:
        raw = value
    return [normalized for item in list_value(raw) if (normalized := user_value(item))]


def source_url(issue: dict[str, Any]) -> str | None:
    value = issue.get("url") or issue.get("browse_url") or issue.get("self")
    return blank_to_none(value)


def text_or_none(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        return value
    return str(value)
