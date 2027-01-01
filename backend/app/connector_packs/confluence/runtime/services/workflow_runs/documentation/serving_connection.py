"""The connection that serves the documentation space, with its instance and space allowlist."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from ....models import WorkflowRun
from ...confluence_connector.access import space_allowed
from ...confluence_connector.instance import confluence_instance
from ...named_connections.service_config import ConnectionRefusalError, service_connection_config
from ...project.service import get_project_config
from .target import PROVIDER, ConnectionUnavailableError, ServedPage


async def served_confluence(db: AsyncSession, run: WorkflowRun, space_key: str) -> ServedPage:
    base = await get_project_config(run.project_id, db)
    try:
        served = await service_connection_config(db, PROVIDER, base=base, keys=(space_key,))
    except ConnectionRefusalError as error:
        raise ConnectionUnavailableError(error.code or "connection_refused") from None
    instance = confluence_instance(served.config.get("confluence_url"))
    if not instance:
        raise ConnectionUnavailableError("confluence_url_invalid")
    return ServedPage(served.connection_id, served.name, instance, dict(served.config))


__all__ = ["served_confluence", "space_allowed"]
