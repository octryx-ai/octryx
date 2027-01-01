"""Confluence and Jira: named connections bound to space keys and project keys."""

from __future__ import annotations

import re
from typing import Any

from app.services.named_connections.descriptor import (
    CASE_UPPER,
    UNSCOPED_DEFAULT,
    Allowlist,
    Binding,
    ConnectorDescriptor,
)
from app.services.named_connections.descriptors._preset_unit import preset_unit
from app.services.named_connections.descriptors.atlassian import complete_unit

FORM_ATLASSIAN = "atlassian_auth"
_ISSUE_KEY = re.compile(r"^([A-Za-z][A-Za-z0-9_]*)-\d+$")


def _text(value: object) -> str:
    return value.strip() if isinstance(value, str) else ""


def issue_project(value: object) -> str | None:
    match = _ISSUE_KEY.fullmatch(_text(value))
    return match.group(1) if match else None


def _jira_keys(tool_name: str, params: dict) -> tuple[str, ...]:
    raw = [_text(params.get("project_key")), issue_project(params.get("ticket_id")) or ""]
    ticket_ids = params.get("ticket_ids")
    if isinstance(ticket_ids, list):
        raw.extend(issue_project(item) or "" for item in ticket_ids)
    return tuple(raw)


def _jira_result_key(item: Any) -> str | None:
    return issue_project(item.get("key")) if isinstance(item, dict) else None


JIRA = ConnectorDescriptor(
    connector="jira",
    binding=Binding("project", "Projects", r"[A-Za-z][A-Za-z0-9_]{0,63}", CASE_UPPER, "PROJ1, PROJ2"),
    fields=preset_unit("jira"),
    usable_field="jira_url",
    request_keys=_jira_keys,
    allowlist=Allowlist("jira_allowed_projects"),
    unscoped=UNSCOPED_DEFAULT,
    fan_out_tools=frozenset({"search_jira_tickets"}),
    # An unrestricted default never reports an issue of a bound project (read by its own account).
    result_key=_jira_result_key,
    complete=complete_unit("jira"),
    form=FORM_ATLASSIAN,
    lists_visible_scopes=True,
)
