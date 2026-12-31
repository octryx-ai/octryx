"""A person's Workspaces, narrowed to those a grant or chat session is bound to."""

from __future__ import annotations

from collections.abc import Collection

from sqlalchemy.ext.asyncio import AsyncSession

from .memberships import get_user_project_ids


async def bound_member_project_ids(
    db: AsyncSession, user_id: str, bound_project_ids: Collection[str] | None
) -> set[str]:
    project_ids = set(await get_user_project_ids(user_id, db))
    if bound_project_ids:
        project_ids &= set(bound_project_ids)
    return project_ids


__all__ = ["bound_member_project_ids"]
