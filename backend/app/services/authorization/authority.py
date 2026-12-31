"""Who holds admin authority: the platform admin role, the admin-panel permissions, and the Workspace admin roles."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Permission, Role, User, UserProject, UserRole
from ..security_permissions import user_has_permission

__all__ = [
    "ADMIN_PANEL_PERMISSIONS",
    "ADMIN_ROLE",
    "PROJECT_ADMIN_ROLES",
    "has_permission",
    "holds_platform_admin_access",
    "is_global_admin",
    "responsible_admin_ids",
]

ADMIN_ROLE = "admin"

#: The roles that administer one Workspace; they grant no platform authority.
PROJECT_ADMIN_ROLES = frozenset({"admin", "owner"})
#: The permissions the admin-panel routes delegate to (``_require_admin_permission_api``). A holder of one of them may
#: reach the admin surface (``web/route_gates/admin_surface_gate``); the route still checks the exact one.
ADMIN_PANEL_PERMISSIONS = frozenset(
    {
        ("api_keys", "read"),
        ("api_keys", "write"),
        ("audit", "read"),
        ("identity_providers", "read"),
        ("identity_providers", "write"),
        ("projects", "read"),
        ("projects", "write"),
        ("roles", "read"),
        ("roles", "write"),
        ("users", "read"),
        ("users", "write"),
    }
)


async def is_global_admin(db: AsyncSession, user_id: str) -> bool:
    rows = await db.execute(
        select(Role.name).join(UserRole, UserRole.role_id == Role.id).where(UserRole.user_id == user_id)
    )
    return ADMIN_ROLE in {row[0] for row in rows.all()}


async def has_permission(db: AsyncSession, user_id: str, *, resource: str, action: str) -> bool:
    user = await db.get(User, user_id)
    if user is None or not user.is_active:
        return False
    return await user_has_permission(db, user_id, resource=resource, action=action)


async def holds_platform_admin_access(db: AsyncSession, user_id: str) -> bool:
    if await is_global_admin(db, user_id):
        return True
    rows = await db.execute(
        select(Permission.resource, Permission.action)
        .join(Role, Role.id == Permission.role_id)
        .join(UserRole, UserRole.role_id == Role.id)
        .where(UserRole.user_id == user_id)
    )
    return any((resource, action) in ADMIN_PANEL_PERMISSIONS for resource, action in rows.all())


async def responsible_admin_ids(db: AsyncSession, workspace_id: str | None) -> list[str]:
    # The active admins and owners of the Workspace answer for it; without one, the active platform admins do.
    if workspace_id:
        own = await db.execute(
            select(UserProject.user_id)
            .join(User, User.id == UserProject.user_id)
            .where(
                UserProject.project_id == workspace_id,
                UserProject.role.in_(sorted(PROJECT_ADMIN_ROLES)),
                User.is_active,
            )
        )
        if ids := set(own.scalars()):
            return sorted(ids)
    platform = await db.execute(
        select(User.id)
        .join(UserRole, UserRole.user_id == User.id)
        .join(Role, Role.id == UserRole.role_id)
        .where(Role.name == ADMIN_ROLE, User.is_active)
    )
    return sorted(set(platform.scalars()))
