"""Following an invocation while a caller waits: each look is a short session of its own, so a stream or a long-poll
never holds a database connection between looks."""

from __future__ import annotations

from types import SimpleNamespace

from fastapi import HTTPException

from ....models import User
from ....models.integration import Invocation
from .service import readable_invocation


def snapshot(invocation: Invocation) -> SimpleNamespace:
    return SimpleNamespace(**{column.key: getattr(invocation, column.key) for column in Invocation.__table__.columns})


async def look(user_id: str, invocation_id: str) -> SimpleNamespace | None:
    from ....db import core as db_core

    async with db_core.async_session_factory() as db:
        user = await db.get(User, user_id)
        if user is None:
            return None
        try:
            return snapshot(await readable_invocation(db, user, invocation_id))
        except HTTPException:
            return None


__all__ = ["look", "snapshot"]
