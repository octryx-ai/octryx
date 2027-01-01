from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.connector_packs.jira.signin import KEY as JIRA
from app.models.integration.webhook import Webhook
from app.services.connector_auth.atlassian import auth_headers, request_auth
from app.services.inbound_alerts.change_poller import poll_window_minutes, utc_timestamp
from app.services.inbound_alerts.tracker_access import OpenTrackerAccess
from app.services.outbound_egress import CONNECTION_JIRA
from app.services.secure_work.intake import connections
from app.services.secure_work.intake.connection_access import ConnectionAccess, connection_base_url
from app.services.secure_work.tracker_read import release_for_read


async def jira_access(db: AsyncSession, project_id: str | None) -> ConnectionAccess | None:
    config = await connections.connection_config_of(db, project_id, "jira", "default") or {}
    base_url = connection_base_url(config, "jira_url")
    authorization, http_auth = auth_headers(JIRA, config), request_auth(JIRA, config)
    if not base_url or not (authorization or http_auth):
        return None
    await release_for_read(db)
    return ConnectionAccess(CONNECTION_JIRA, base_url, config, {"Accept": "application/json", **authorization},
                            http_auth)


async def fetch(
    db: AsyncSession, webhook: Webhook, since: datetime, limit: int, *, open_access: OpenTrackerAccess = jira_access
) -> list[dict[str, Any]]:
    from app.services.inbound_alerts.jira_changes import read_changed_issues

    query = (webhook.poll_query or "").strip()
    # Relative window: Jira reads absolute dates in the account's time zone, minutes back are unambiguous.
    window = f"updated >= -{poll_window_minutes(since)}m"
    jql = f"({query}) AND {window} ORDER BY updated ASC" if query else f"{window} ORDER BY updated ASC"
    changes = []
    for issue in await read_changed_issues(db, webhook.project_id, jql, limit, open_access=open_access):
        fields = issue.get("fields") or {}
        status = fields.get("status") if isinstance(fields.get("status"), dict) else {}
        priority = fields.get("priority") if isinstance(fields.get("priority"), dict) else {}
        changes.append({
            "key": issue.get("key"), "summary": fields.get("summary"), "status": status.get("name"),
            "priority": priority.get("name"), "updated": fields.get("updated"),
            "_updated_utc": utc_timestamp(fields.get("updated")),
        })
    return changes
