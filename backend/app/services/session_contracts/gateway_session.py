"""The gateway session a launcher's session key names, only for its own person and Workspace."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Session

GATEWAY_SESSION_KEY_METADATA = "gateway_session_key"
EXTERNAL_AGENT_TYPE = "external_agent"


async def bound_gateway_session(
    db: AsyncSession, *, user_id: str, workspace_id: str, session_key: str | None
) -> Session | None:
    try:
        key = str(uuid.UUID(str(session_key or "")))
    except ValueError:
        return None
    session = (
        await db.execute(
            select(Session)
            .where(
                Session.agent_type == EXTERNAL_AGENT_TYPE,
                Session.metadata_[GATEWAY_SESSION_KEY_METADATA].as_string() == key,
            )
            .limit(1)
        )
    ).scalar_one_or_none()
    if session is None or session.user_id != user_id or session.project_id != workspace_id:
        return None
    return session


__all__ = ["EXTERNAL_AGENT_TYPE", "GATEWAY_SESSION_KEY_METADATA", "bound_gateway_session"]
