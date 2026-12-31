"""Recently changed Jira issues, read through the Workspace's Jira connection (no Work intake involved)."""

from __future__ import annotations

from typing import Any

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from ..jira_connector.api import CLOUD_SEARCH_PATH, is_jira_cloud, jira_search
from ..jira_connector.api_versions import api_versions, remember_api_version
from ..jira_connector.issue_scope import allowed_issues
from ..jira_connector.jql import confine_jql, jql_problem, project_clause
from ..jira_connector.projects import allowed_projects_of
from .tracker_access import OpenTrackerAccess

CODE_NOT_CONFIGURED = "jira_connection_not_configured"
CODE_ANSWER_UNUSABLE = "tracker_answer_unusable"
FIELDS = ("summary", "status", "priority", "updated")


def _require_issues(response: httpx.Response) -> dict[str, Any]:
    # A missing list is not an empty one: the poller would move on and lose the changes.
    try:
        payload = response.json()
    except ValueError:
        raise RuntimeError(CODE_ANSWER_UNUSABLE) from None
    rows = payload.get("issues") if isinstance(payload, dict) else None
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        raise RuntimeError(CODE_ANSWER_UNUSABLE)
    return payload


async def _check_cloud_page(response: httpx.Response) -> None:
    if response.is_success and response.request.url.path.endswith(CLOUD_SEARCH_PATH):
        await response.aread()
        _require_issues(response)


async def _search_page(client: httpx.AsyncClient, jira_url: str, path: str, *, headers: dict[str, str],
                       params: dict[str, Any]) -> tuple[dict[str, Any], str]:
    for version in api_versions(jira_url):
        response = await client.get(f"{jira_url}/rest/api/{version}{path}", headers=headers, params=params)
        if response.status_code != 404:
            break
    response.raise_for_status()
    payload = _require_issues(response)
    remember_api_version(jira_url, version)
    return payload, version


def _confined(jql: str, allowed: list[str] | None) -> str:
    if allowed is None:
        return jql
    if problem := jql_problem(jql):
        raise RuntimeError(problem)
    return confine_jql(jql, project_clause(allowed))


async def _read(client: httpx.AsyncClient, jira_url: str, headers: dict[str, str], *, cloud: bool, jql: str,
                limit: int, allowed: list[str] | None) -> list[dict[str, Any]]:
    issues: list[dict[str, Any]] = []
    token: str | None = None
    offset = 0
    while len(issues) < limit:
        found = await jira_search(
            client, jira_url, headers=headers, cloud=cloud, jql=jql, fields=FIELDS, max_results=limit - len(issues),
            start_at=offset, page_token=token, server_params={"validateQuery": "strict"}, api_get=_search_page)
        # The offset counts what Jira listed, not what was kept: a dropped issue must not repeat or end the paging.
        offset += len(found.issues)
        issues.extend(allowed_issues(found.issues, allowed))
        token = found.next_page_token
        if not found.issues or found.is_last or (cloud and token is None):
            break
    return issues


async def read_changed_issues(db: AsyncSession, project_id: str | None, jql: str, limit: int, *,
                              open_access: OpenTrackerAccess) -> list[dict[str, Any]]:
    access = await open_access(db, project_id)
    if access is None:
        raise RuntimeError(CODE_NOT_CONFIGURED)
    allowed = allowed_projects_of(access.config)
    confined = _confined(jql, allowed)
    cloud = is_jira_cloud(access.base_url, access.config)
    # A redirected POST search would come back as a GET of another page.
    async with access.client(follow_redirects=not cloud, event_hooks={"response": [_check_cloud_page]}) as client:
        try:
            return await _read(client, access.base_url, access.headers, cloud=cloud, jql=confined, limit=limit,
                               allowed=allowed)
        except httpx.TooManyRedirects:
            raise RuntimeError(CODE_ANSWER_UNUSABLE) from None
        except httpx.HTTPStatusError as error:
            if error.response.is_redirect:
                raise RuntimeError(CODE_ANSWER_UNUSABLE) from None
            if error.response.status_code == 400:
                raise RuntimeError("jql_invalid") from error
            raise


__all__ = ["read_changed_issues"]
