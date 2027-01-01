"""The configuration of a project. Who has access to it: ``workspace_access``, still importable from here."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Project
from ..registered_repositories import registered_repositories
from ..runtime_policy_bundle import apply_runtime_policy_bundle
from ..workspace_access.memberships import get_project_access_details, get_user_project_ids
from ..workspace_access.role_grants import DEFAULT_PROJECT_ACCESS_ROLE, PROJECT_ROLE_ACCESS_CONFIG_KEY
from ..workspace_connector_config import merge_tool_configs_into_project_config


async def get_project_config(project_id: str | None, db: AsyncSession) -> dict:
    """Resolve the project configuration: ``Project.config`` merged with the tool configs."""
    if not project_id:
        return await merge_tool_configs_into_project_config(db, None, {})

    result = await db.execute(select(Project).where(Project.id == project_id))
    project = result.scalar_one_or_none()
    if not project:
        return await merge_tool_configs_into_project_config(db, None, {})

    config = dict(project.config) if project.config else {}
    merged = await merge_tool_configs_into_project_config(db, project_id, config)
    if registered := await registered_repositories(db, project_id):
        listed = [entry for entry in (merged.get("bitbucket_allowed_repos") or []) if entry]
        merged["bitbucket_allowed_repos"] = [*listed, *registered]
    from ..classification_tool_policy import CLASSIFICATION_TOOL_POLICY_KEY, classification_tool_policy_section

    # Set last, from the row's own classification: no stored key or tool config can supply it.
    return {
        **apply_runtime_policy_bundle(merged),
        CLASSIFICATION_TOOL_POLICY_KEY: await classification_tool_policy_section(
            db, project.config, project_id=project_id
        ),
    }


async def get_project_config_for_user(project_id: str, user_id: str, db: AsyncSession) -> dict:
    """Get project config, verifying user has access."""
    user_project_ids = await get_user_project_ids(user_id, db)
    if project_id not in user_project_ids:
        return {}
    return await get_project_config(project_id, db)


__all__ = [
    "DEFAULT_PROJECT_ACCESS_ROLE", "PROJECT_ROLE_ACCESS_CONFIG_KEY", "get_project_access_details",
    "get_project_config", "get_project_config_for_user", "get_user_project_ids",
]
