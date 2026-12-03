"""Rows for the fixed user and session ids some tests pass to services ("admin", "u1", ...): audit, grant and session
columns hold keys, which every test connection enforces."""

from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Session, User

# The literal ids service tests act as; each gets an inactive row so its audit, grant and session keys hold.
ACTOR_IDS = ("admin", "provider-audit-admin", "runtime-audit-admin", "u1", "user-1", "test-user", "other-user",
             "requester-id", "bot")


async def ensure_actor_users(db: AsyncSession, *actor_ids: str) -> None:
    for actor_id in actor_ids or ACTOR_IDS:
        if await db.get(User, actor_id) is None:
            db.add(User(id=actor_id, username=f"actor-{actor_id}", email=f"actor-{actor_id}@example.invalid",
                        password_hash="disabled", is_active=False))
    await db.flush()


async def new_session(db: AsyncSession, user_id: str = "u1") -> str:
    await ensure_actor_users(db, user_id)
    session = Session(id=str(uuid.uuid4()), user_id=user_id, agent_type="diagnosis", status="active", metadata_={})
    db.add(session)
    await db.flush()
    return session.id


__all__ = ["ACTOR_IDS", "ensure_actor_users", "new_session"]
