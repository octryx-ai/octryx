"""Whether, and with which connection, a question may be posted on a Work item's Jira issue right now."""

from __future__ import annotations

from dataclasses import dataclass, field

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import WorkItem
from ..connector_auth.atlassian import auth_headers, request_auth
from ..jira_connector.api import is_jira_cloud
from ..jira_connector.issue_scope import issue_in_allowlist
from ..jira_connector.projects import allowed_projects_of
from ..secure_work.activation import CODE_WRITE_DISABLED, WorkActivationError
from ..secure_work.item_connection import work_item_connection_config
from ..secure_work.lifecycle_transitions import default_workflow_for_item
from ..secure_work.sync_policy import load_item_intake, require_write_back
from ..secure_work.workflow_mapping import normalize_workflow_mappings, normalize_workflow_states

REASON_WRITE_DISABLED = "jira_write_back_disabled"


@dataclass(frozen=True, slots=True)
class JiraAccess:
    base_url: str
    cloud: bool
    headers: dict[str, str] = field(repr=False)
    auth: httpx.Auth | None = field(repr=False)


async def write_back_reason(db: AsyncSession, item: WorkItem) -> str | None:
    workflow = await default_workflow_for_item(db, item)
    if workflow is None:
        return "no_workflow"
    try:
        await require_write_back(db, item.id, workflow.id)
    except WorkActivationError as refused:
        return REASON_WRITE_DISABLED if refused.code == CODE_WRITE_DISABLED else refused.code
    await db.refresh(workflow)  # the session may hold a mapping another process has changed
    states = normalize_workflow_states(workflow.states_json)
    mapping = normalize_workflow_mappings(workflow.mappings_json, states=states).get(str(item.work_state or ""), {})
    return None if mapping.get("sync_back") else "jira_mapping_not_synced"


async def jira_access(db: AsyncSession, item: WorkItem) -> tuple[JiraAccess | None, str]:
    await load_item_intake(db, item)  # the intake names the connection: its stored row, not an earlier read
    config, refused = await work_item_connection_config(db, item, "jira")
    if refused:
        return None, refused
    if not issue_in_allowlist({"key": item.source_key}, allowed_projects_of(config)):
        return None, "scope_not_allowed"
    base_url = str(config.get("jira_url") or "").rstrip("/")
    authorization, http_auth = auth_headers("jira", config), request_auth("jira", config)
    if not base_url or not (authorization or http_auth):
        return None, "jira_not_configured"
    headers = {**authorization, "Accept": "application/json", "Content-Type": "application/json"}
    return JiraAccess(base_url, is_jira_cloud(base_url, config), headers, http_auth), ""


__all__ = ["JiraAccess", "jira_access", "write_back_reason"]
