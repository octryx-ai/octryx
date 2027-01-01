from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.authorization.authority import is_global_admin

from ...models import Role, User, UserRole


def channel_plugin_id(channel_type: str) -> str:
    normalized = str(channel_type or "").strip().lower()
    return {"email": "email", "slack": "slack", "teams": "msteams"}.get(normalized, normalized)


async def require_admin_user(db: AsyncSession, current_user: User) -> None:
    if not await is_global_admin(db, current_user.id):
        raise HTTPException(status_code=403, detail="Admin access required")


async def user_role_names(db: AsyncSession, user_id: str) -> set[str]:
    rows = await db.execute(
        select(Role.name).join(UserRole, UserRole.role_id == Role.id).where(UserRole.user_id == user_id)
    )
    return {row[0] for row in rows.all()}
