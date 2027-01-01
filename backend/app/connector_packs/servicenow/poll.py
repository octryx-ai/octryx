from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.integration.webhook import Webhook
from app.services.connector_auth.servicenow import resolve_servicenow_auth
from app.services.inbound_alerts.change_poller import poll_window_minutes, utc_timestamp
from app.services.inbound_alerts.tracker_access import OpenTrackerAccess
from app.services.outbound_egress import CONNECTION_SERVICENOW
from app.services.secure_work.intake import connections
from app.services.secure_work.intake.connection_access import ConnectionAccess, connection_base_url
from app.services.secure_work.tracker_read import release_for_read
from app.services.servicenow_scripted import ScriptedEndpointError, scripted_api


async def servicenow_access(db: AsyncSession, project_id: str | None) -> ConnectionAccess | None:
    config = await connections.connection_config_of(db, project_id, "servicenow", None) or {}
    base_url, credential = connection_base_url(config, "servicenow_url"), resolve_servicenow_auth(config)
    if not base_url or credential is None:
        return None
    try:
        scripted_api(config)  # an invalid endpoint configuration refuses the whole connection
    except ScriptedEndpointError:
        return None
    await release_for_read(db)
    return ConnectionAccess(CONNECTION_SERVICENOW, base_url, config,
                            {"Accept": "application/json", **credential.headers()}, credential.http_auth())


async def fetch(
    db: AsyncSession,
    webhook: Webhook,
    since: datetime,
    limit: int,
    *,
    open_access: OpenTrackerAccess = servicenow_access,
) -> list[dict[str, Any]]:
    from app.services.inbound_alerts.servicenow_changes import read_changed_incidents

    # Relative window and raw (UTC) values: no dependence on the integration user's time zone.
    window = f"sys_updated_onRELATIVEGT@minute@ago@{poll_window_minutes(since)}"
    query = "^".join(part for part in ((webhook.poll_query or "").strip(), window, "ORDERBYsys_updated_on") if part)
    return [{**record, "_updated_utc": utc_timestamp(record.get("sys_updated_on"))}
            for record in await read_changed_incidents(db, webhook.project_id, query, limit, open_access=open_access)]
