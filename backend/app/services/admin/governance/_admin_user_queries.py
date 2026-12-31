"""The serialized admin view of one user, with the role and group names behind it."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ....models import IdentityGroup, Role, User, UserGroup, UserRole
from .admin_identity_group_service import serialize_group


def serialize_user(user: User, roles: list[str], groups: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    return {
        "id": user.id,
        "username": user.username,
        "email": user.email or "",
        "display_name": user.display_name or user.username,
        "account_type": user.account_type or "human",
        "roles": roles,
        "groups": groups or [],
        "is_active": user.is_active,
        "created_at": user.created_at.isoformat() if user.created_at else "",
    }


async def _list_role_names(db: AsyncSession, user_id: str) -> list[str]:
    role_result = await db.execute(
        select(Role.name).join(UserRole, UserRole.role_id == Role.id).where(UserRole.user_id == user_id)
    )
    return [row[0] for row in role_result.all()]


async def _list_groups(db: AsyncSession, user_id: str) -> list[dict[str, Any]]:
    group_result = await db.execute(
        select(IdentityGroup)
        .join(UserGroup, UserGroup.group_id == IdentityGroup.id)
        .where(UserGroup.user_id == user_id)
    )
    return [serialize_group(group) for group in group_result.scalars().all()]
