"""Jira and service desk sources: the Workspace's Jira connector searches the bound project as the run's requester,
with quoted JQL values and relative windows ("-1440m") so the Jira server's time zone cannot shift them."""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.services.jira_connector.projects import allowed_projects_of

from .connector_read import MAX_VALUE, connector_answer, query_kinds
from .contract import SourceContractError, SourceRequest, minutes_ago

SEARCH_TOOL = "search_jira_tickets"
_PROJECT = re.compile(r"^[A-Z][A-Z0-9_]{1,19}$")


def jira_admits(config: dict[str, Any], settings: dict[str, Any]) -> None:
    # The connector would confine a JQL search to its allowlist and answer "nothing"; a source says so instead.
    allowed, key = allowed_projects_of(config), str(settings.get("project_key") or "")
    if allowed and key not in allowed:
        raise SourceContractError("source_not_allowed",
                                  f"The Workspace's Jira connection does not allow the project '{key}'.")


def jira_settings(raw: dict[str, Any]) -> dict[str, Any]:
    key = str(raw.get("project_key") or "").strip().upper()
    if not _PROJECT.match(key):
        raise SourceContractError("source_settings_invalid", "Name the Jira project by its key, like 'OPS'.")
    return {"project_key": key}


def _quoted(value: Any) -> str:
    text = str(value).strip()
    if not text or len(text) > MAX_VALUE or any(ord(char) < 32 for char in text):
        raise SourceContractError("source_query_invalid", "A query value is one line of text.")
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def jql(project_key: str, query: dict[str, Any]) -> str:
    parts = [f"project = {_quoted(project_key)}"]
    for bound, operator in (("since", ">="), ("until", "<=")):
        if (minutes := minutes_ago(query.get(bound))) is not None:
            parts.append(f"updated {operator} -{minutes}m")
    for field in ("status", "assignee"):
        if query.get(field) not in (None, ""):
            parts.append(f"{field} = {_quoted(query[field])}")
    if query.get("text") not in (None, ""):
        parts.append(f"text ~ {_quoted(query['text'])}")
    if kinds := query_kinds(query):
        parts.append(f"issuetype in ({', '.join(_quoted(kind) for kind in kinds)})")
    return " AND ".join(parts) + " ORDER BY updated DESC"


def _start(cursor: Any) -> int:
    if cursor in (None, ""):
        return 0
    if not (str(cursor).isascii() and str(cursor).isdecimal()):
        raise SourceContractError("source_query_invalid", "The cursor is the one the previous page answered.")
    return int(str(cursor))


def _item(ticket: dict[str, Any], *, customer_side: bool) -> dict[str, Any]:
    key = str(ticket.get("ticket_id") or "")
    return {"id": key, "title": ticket.get("summary") or key, "kind": ticket.get("issue_type"),
            "status": ticket.get("status"), "assignee": ticket.get("assignee"), "parent": ticket.get("parent"),
            # In a service desk the reporter is the customer who raised the request.
            "customer": ticket.get("reporter") if customer_side else None,
            "created_at": ticket.get("created"), "updated_at": ticket.get("updated"), "link": ticket.get("source_url"),
            "raw": {field: ticket.get(field) for field in ("priority", "reporter", "creator") if ticket.get(field)}}


async def _search(db: AsyncSession, request: SourceRequest, *, customer_side: bool) -> dict[str, Any]:
    query, start = request.query, _start(request.query.get("cursor"))
    key = str(request.settings.get("project_key") or "")
    # project_key routes a named Jira connection by project, so one that does not serve it refuses openly.
    answer = await connector_answer(db, request, SEARCH_TOOL, {
        "jql": jql(key, query), "project_key": key, "limit": query["limit"], "start_at": start})
    tickets = [ticket for ticket in answer.get("results") or [] if isinstance(ticket, dict)]
    page = int(answer.get("max_results") or query["limit"])
    return {"items": [_item(ticket, customer_side=customer_side) for ticket in tickets],
            "next_cursor": str(start + len(tickets)) if tickets and len(tickets) >= page else None}


async def jira_items(db: AsyncSession, request: SourceRequest) -> dict[str, Any]:
    return await _search(db, request, customer_side=False)


async def jsm_items(db: AsyncSession, request: SourceRequest) -> dict[str, Any]:
    return await _search(db, request, customer_side=True)


__all__ = ["connector_answer", "jira_admits", "jira_items", "jira_settings", "jql", "jsm_items", "query_kinds"]


def register(register_source) -> None:
    register_source("jira", jira_items, title="Jira", settings=jira_settings, admits=jira_admits,
                    lists="the team's Jira issues: what changed, status, who works on what, issue type")
    register_source("jsm", jsm_items, external=True, title="Jira Service Management", settings=jira_settings,
                    admits=jira_admits,
                    lists="requests customers raised at the service desk: status, assignee, customer")
