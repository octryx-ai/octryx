"""Persisted Work contracts and safety rules that survive provider removal."""

from typing import Any

# Public analysis settings and worker state. Configuration survives removal and reinstallation.
INCIDENT_FLAG = "servicenow_new_incidents"
TICKET_LABEL = "jira_label"
TRIAGE_WORKFLOW_KEY = "jira-intake-triage"


def worker_scan(runtime: Any) -> dict[str, str | None]:
    scan = runtime.last_jira_scan
    return {"last_jira_scan": scan.isoformat() if scan else None}


# Old approvals predate ticket_source. A missing source must never select a replacement connector.
LEGACY_SOURCE = "jira"
LEGACY_TICKET_PROJECT = "jira_project"
LEGACY_TICKET = "jira"


def ticket_fields(source: str | None, ticket: Any, project: str | None) -> dict[str, Any]:
    if source == LEGACY_SOURCE:
        return {LEGACY_TICKET: ticket, LEGACY_TICKET_PROJECT: project}
    return {"ticket": ticket, "ticket_project": project}


def ticket_field(record: dict[str, Any]) -> str:
    return LEGACY_TICKET if LEGACY_TICKET in record else "ticket"


# Delivery restrictions apply to historic configurations even without the matching provider.
PROTECTED_CLIENTS = frozenset({"gh", "glab", "hub", "jira", "acli", "bb"})
PROTECTED_CONNECTORS = ("jira", "github", "gitlab", "bitbucket")
PROTECTED_HOSTS = frozenset({"github.com", "api.github.com", "gitlab.com", "bitbucket.org", "api.bitbucket.org",
                            "atlassian.net", "atlassian.com"})
HISTORIC_WRITE_PREFIXES = frozenset({"jira", "confluence"})

# Keep receipt identifiers stable across removal and reinstallation to avoid duplicate writes.
ISSUE_PREFIX = "jira.issue:"
TICKET_SLOT = ISSUE_PREFIX + "ticket"
FOLLOW_UP_SLOT = ISSUE_PREFIX + "follow_up"
STORY_SLOT = ISSUE_PREFIX + "story:"
COMMENT_PREFIX = "jira.comment:"
ROUND_PREFIX = "jira.round_comment:"
RAW_STATUS_KEYS = frozenset({"jira_status"})
_RESULT_KEY = "jira"


def link_slot(key: str) -> str:
    return f"jira.link:{key}"


def ticket_project(context: dict[str, Any]) -> Any:
    return context.get("jira_project_key")


def stored_reply(value: Any) -> dict[str, Any]:
    return {_RESULT_KEY: value}


def tracker_reply(record: dict[str, Any]) -> dict[str, Any] | None:
    value = record.get("source_sync", record.get(_RESULT_KEY))
    return value if isinstance(value, dict) else None


def neutral_seed_wording(definition: dict[str, Any]) -> dict[str, Any]:
    from copy import deepcopy

    copy = deepcopy(definition)
    for node in copy.get("nodes", []):
        if node.get("id") == "docs" and isinstance(node.get("label"), str):
            node["label"] = node["label"].replace("in Confluence (optional)", "in the knowledge base (optional)")
        if node.get("id") == "split":
            contract = node.get("config", {}).get("workflow_contract") or {}
            if isinstance(contract.get("when_to_use"), str):
                contract["when_to_use"] = contract["when_to_use"].replace("under a Jira epic", "under an external epic")
    return copy
