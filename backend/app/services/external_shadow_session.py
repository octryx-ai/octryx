"""The platform session that stands for an external client's session or request, already ended when it is written."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ..models import Session, User
from ..time_utils import utc_now
from .session_contracts.gateway_session import EXTERNAL_AGENT_TYPE

EXTERNAL_PROVIDER = "claude_code"


async def create_external_shadow_session(
    db: AsyncSession,
    *,
    user: User,
    project_id: str | None,
    grant_id: str | None,
    client: str = EXTERNAL_PROVIDER,
    source_metadata: dict[str, Any] | None = None,
) -> Session:
    session = Session(
        id=str(uuid.uuid4()),
        user_id=user.id,
        project_id=project_id,
        agent_type=EXTERNAL_AGENT_TYPE,
        status="completed",
        origin="mcp",
        ended_at=utc_now(),
        metadata_={
            "external_source": client,
            "oauth_grant_id": grant_id,
            **(source_metadata or {}),
        },
    )
    db.add(session)
    await db.flush()
    return session


__all__ = ["create_external_shadow_session"]
