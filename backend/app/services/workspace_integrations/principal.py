"""The principal a Workspace integration acts as: a non-person account that is a member of its one Workspace only."""

from __future__ import annotations

import secrets
import uuid

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import ProjectUserRoleAssignment, Role, User, UserProject, UserRole, WorkspaceIntegration
from ..auth.tokens import hash_password

ACCOUNT_TYPE_INTEGRATION = "integration"
PLATFORM_ROLE = "viewer"
WORKSPACE_ROLE = "member"
_EMAIL_DOMAIN = "integration.octryx.invalid"


def principal_username(integration_id: str) -> str:
    return f"integration-{integration_id}"


async def create_principal(db: AsyncSession, *, integration_id: str, workspace_id: str, name: str) -> User:
    username = principal_username(integration_id)
    role = (await db.execute(select(Role).where(Role.name == PLATFORM_ROLE))).scalar_one_or_none()
    if role is None:
        raise RuntimeError(f"The '{PLATFORM_ROLE}' role is not seeded")
    user = User(
        id=str(uuid.uuid4()),
        username=username,
        email=f"{username}@{_EMAIL_DOMAIN}",
        # Never used: an integration signs in with its keys only.
        password_hash=hash_password(secrets.token_urlsafe(48)),
        auth_source=ACCOUNT_TYPE_INTEGRATION,
        account_type=ACCOUNT_TYPE_INTEGRATION,
        display_name=principal_display_name(name),
        is_active=True,
    )
    db.add(user)
    await db.flush()
    db.add(UserRole(user_id=user.id, role_id=role.id))
    db.add(UserProject(user_id=user.id, project_id=workspace_id, role=WORKSPACE_ROLE))
    db.add(ProjectUserRoleAssignment(user_id=user.id, project_id=workspace_id, role_name=WORKSPACE_ROLE))
    await db.flush()
    return user


def principal_display_name(name: str) -> str:
    return f"{name} (integration)"[:200]


async def principal_workspaces(db: AsyncSession, user_ids: list[str]) -> dict[str, str]:
    if not user_ids:
        return {}
    rows = await db.execute(select(WorkspaceIntegration.principal_user_id, WorkspaceIntegration.project_id)
                            .where(WorkspaceIntegration.principal_user_id.in_(user_ids)))
    return {str(principal): str(workspace) for principal, workspace in rows.all()}


def _foreign_principal() -> HTTPException:
    return HTTPException(status_code=409, detail={
        "state": "denied", "code": "integration_principal",
        "message": "An integration is a member of its own Workspace only."})


async def refuse_foreign_principals(db: AsyncSession, workspace_id: str, user_ids: list[str]) -> None:
    if any(home != workspace_id for home in (await principal_workspaces(db, user_ids)).values()):
        raise _foreign_principal()


async def refuse_principal(db: AsyncSession, user_id: str) -> None:
    # A group can reach several Workspaces: an integration is in none.
    if await principal_workspaces(db, [user_id]):
        raise _foreign_principal()


__all__ = [
    "ACCOUNT_TYPE_INTEGRATION", "create_principal", "principal_display_name", "principal_username",
    "principal_workspaces", "refuse_foreign_principals", "refuse_principal",
]
