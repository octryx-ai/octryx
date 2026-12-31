"""Read-only identity checks for automation. Provisioning stays with each service."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .user import ProjectUserRoleAssignment, Role, UserProject, UserRole

ACCOUNT_TYPE_WEBHOOK_SERVICE = "webhook_service"
SERVICE_USER_ROLE = "viewer"
SERVICE_USER_PROJECT_ROLE = "viewer"


def webhook_service_username(webhook_id: str) -> str:
    return f"webhook-service-{webhook_id}"


async def has_viewer_binding(db: AsyncSession, user_id: str, project_id: str) -> bool:
    role_query = select(Role.name).join(UserRole, UserRole.role_id == Role.id).where(UserRole.user_id == user_id)
    roles = (await db.execute(role_query)).scalars().all()
    memberships = (
        await db.execute(select(UserProject.project_id, UserProject.role).where(UserProject.user_id == user_id))
    ).all()
    assignments = (
        await db.execute(
            select(ProjectUserRoleAssignment.project_id, ProjectUserRoleAssignment.role_name)
            .where(ProjectUserRoleAssignment.user_id == user_id)
        )
    ).all()
    wanted = [(project_id, SERVICE_USER_PROJECT_ROLE)]
    return (
        list(roles) == [SERVICE_USER_ROLE]
        and [tuple(row) for row in memberships] == wanted
        and [tuple(row) for row in assignments] == wanted
    )
