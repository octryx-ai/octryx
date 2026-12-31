"""Read and write the original Git intelligence and federation wire formats alongside neutral fields."""

from typing import Any

# Redaction markers and event types are part of the signed v1 export format.
KEY_MARKER = "[JIRA_KEY]"
KEY_EVENT = "jira_key"
HISTORICAL_TICKET_TYPES = ("Incident", "Change", "Problem", "JiraIssue")


def redact_ticket_keys(policy: dict[str, Any]) -> bool:
    options = [bool(policy[key]) for key in ("redact_ticket_keys", "redact_jira_keys") if key in policy]
    return any(options) if options else True


def ticket_fields(ticket: str | None) -> dict[str, str | None]:
    return {"ticket": ticket, "jira": ticket}


def read_ticket(item: dict[str, Any]) -> str | None:
    return item.get("ticket", item.get("jira"))


def ticket_lists(tickets: list[str]) -> dict[str, list[str]]:
    return {"tickets": tickets, "jira_tickets": tickets}


def related_tickets(tickets: list[str]) -> dict[str, list[str]]:
    return {"related_tickets": tickets, "related_jira": tickets}


def stored_page_label(page: dict[str, Any]) -> str:
    # Review receipts before provider labels only contained pages from the original importer.
    return page.get("provider_label", "Confluence") or "Page"


def page_identity(provider: str | None, page_id: str, title: str) -> tuple[str, str | None]:
    # Before providers were labelled, page IDs and node keys came from a single namespace.
    owner = provider or "confluence"
    prefix = "page" if owner == "confluence" else f"{owner}-page"
    return f"{prefix}-{page_id or title}", f"{owner}:{page_id}" if page_id else None
