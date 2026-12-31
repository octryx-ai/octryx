"""Runner identity and workspace admission, independent of worker dispatch."""

from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Project

RUNNER_SERVICE_KIND = "runner"
RUNNER_ACCOUNT_TYPE = "runner_service"
WORKSPACE_SWITCH = "server_runners"
SWITCH_FORBIDDEN = "forbidden"


async def pool_allowed(db: AsyncSession, workspace_id: str | None) -> bool:
    project = await db.get(Project, workspace_id) if workspace_id else None
    config = project.config if project is not None and isinstance(project.config, dict) else {}
    return project is not None and config.get(WORKSPACE_SWITCH) != SWITCH_FORBIDDEN
