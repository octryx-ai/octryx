"""Recently changed ServiceNow incidents, read through the Workspace's connection (no Work intake involved)."""

from __future__ import annotations

from typing import Any

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from .tracker_access import OpenTrackerAccess

CODE_NOT_CONFIGURED = "servicenow_connection_not_configured"
CODE_READ_FAILED = "servicenow_read_failed"
CODE_UNREACHABLE = "servicenow_endpoint_unreachable"
CODE_ANSWER_UNUSABLE = "tracker_answer_unusable"
FIELDS = ("number", "short_description", "state", "priority", "sys_updated_on")


async def read_changed_incidents(db: AsyncSession, project_id: str | None, query: str, limit: int, *,
                                 open_access: OpenTrackerAccess) -> list[dict[str, Any]]:
    access = await open_access(db, project_id)
    if access is None:
        raise RuntimeError(CODE_NOT_CONFIGURED)
    params = {"sysparm_query": query, "sysparm_display_value": "false", "sysparm_limit": limit,
              "sysparm_exclude_reference_link": "true", "sysparm_fields": ",".join(FIELDS)}
    try:
        async with access.client(follow_redirects=False) as client:
            response = await client.get(f"{access.base_url}/api/now/table/incident", params=params,
                                        headers=access.headers)
    except httpx.HTTPError:
        raise RuntimeError(CODE_UNREACHABLE) from None
    if response.status_code != 200:
        raise RuntimeError(CODE_READ_FAILED)
    return _incidents(response)


def _incidents(response: httpx.Response) -> list[dict[str, Any]]:
    # A missing list is not an empty one: the poller would move on and lose the changes.
    try:
        payload = response.json()
    except ValueError:
        raise RuntimeError(CODE_ANSWER_UNUSABLE) from None
    records = payload.get("result") if isinstance(payload, dict) else None
    if not isinstance(records, list):
        raise RuntimeError(CODE_ANSWER_UNUSABLE)
    return [{key: record.get(key) for key in FIELDS} for record in records if isinstance(record, dict)]


__all__ = ["read_changed_incidents"]
