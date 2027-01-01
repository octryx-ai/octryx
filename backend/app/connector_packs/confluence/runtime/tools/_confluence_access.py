"""Internal access policy helpers for Confluence tools."""

from typing import Any

from ..services.confluence_connector import access
from ..services.confluence_connector import rules as page_rules
from ..services.confluence_connector.access import normalize_page_rules as normalize_page_rules
from ..services.confluence_connector.access import normalize_space_rules as normalize_space_rules
from ..services.connector_auth.atlassian import auth_headers, request_auth
from ..services.outbound_egress import CONNECTION_CONFLUENCE, egress_transport
from .context import ToolContext


def confluence_auth_headers(context: ToolContext) -> dict[str, str]:
    return auth_headers("confluence", context.project_config)


def confluence_client(context: ToolContext, timeout: float) -> dict[str, Any]:
    return {
        "timeout": timeout,
        "follow_redirects": True,
        "transport": egress_transport(CONNECTION_CONFLUENCE),
        "auth": request_auth("confluence", context.project_config),
    }


def space_allowed(context: ToolContext, space_key: str) -> bool:
    return access.space_allowed(context.project_config, space_key)


def enabled_space_keys(context: ToolContext) -> tuple[str, ...]:
    return tuple(rule["space_key"] for rule in normalize_space_rules(context.project_config) if rule["enabled"])


def page_allowed(
    context: ToolContext,
    *,
    page_id: str | None,
    space_key: str | None,
    ancestor_ids: list[str] | None = None,
) -> bool:
    decision = page_rules.page_decision(
        page_rules.normalize_page_rules(context.project_config.get(page_rules.PAGES_FIELD)),
        page_id=page_id,
        space_key=space_key,
        ancestor_ids=ancestor_ids,
        allowed_spaces=enabled_space_keys(context),
    )
    if decision is not None:
        return decision
    return space_allowed(context, space_key or "")


def complete_ancestor_ids(page: dict[str, Any]) -> list[str] | None:
    ancestors = page.get("ancestors")
    if not isinstance(ancestors, list):
        return None
    ids = []
    for item in ancestors:
        raw = item.get("id") if isinstance(item, dict) else None
        if type(raw) not in (str, int) or isinstance(raw, bool) or not str(raw).strip().isdigit():
            return None
        ids.append(str(raw).strip())
    return ids


def ancestor_ids_of(page: dict[str, Any]) -> list[str] | None:
    ancestors = page.get("ancestors")
    if not isinstance(ancestors, list):
        return None
    return [str(item.get("id")) for item in ancestors if isinstance(item, dict) and item.get("id")]
