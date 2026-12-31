"""A polled Jira change also reaches the workflow runs that watch the issue's Work state (S4b)."""

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession


async def _deliver(db: AsyncSession, payload: dict[str, Any], *, project_id: str) -> None:
    from ..workflow_runs.platform.jira_status import deliver_jira_change

    await deliver_jira_change(db, payload, project_id=project_id)


WATCH = {"jira_change": _deliver}
