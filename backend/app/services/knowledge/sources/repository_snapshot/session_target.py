"""The session's recorded repository binding as a codebase target."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from ....session_contracts.gateway_session import bound_gateway_session
from ...code.codebase import (
    REASON_NO_REPOSITORY_SOURCE,
    REASON_NOT_SYNCED,
    REASON_SYNC_IN_PROGRESS,
    STATE_NEEDS_CONFIGURATION,
    CodebaseRefusal,
)
from ..sync.cursor import SyncCursor
from ..sync.git_config import HEAD_COMMIT
from .binding import repository_connector, session_binding


@dataclass(frozen=True, slots=True)
class SessionRepositoryTarget:
    connector_id: str
    connector_key: str
    head_commit: str
    head_dirty: bool
    head_pushed: bool


async def session_repository_target(
    db: AsyncSession, *, user_id: str, workspace_id: str, session_key: str | None
) -> SessionRepositoryTarget | CodebaseRefusal | None:
    session = await bound_gateway_session(db, user_id=user_id, workspace_id=workspace_id, session_key=session_key)
    binding = session_binding(session) if session is not None else None
    if binding is None:
        return None
    connector_key = str(binding.get("connector_key") or "")
    candidate = ({"repository": connector_key, "repository_url": binding.get("remote"), "commit": None},)
    connector = await repository_connector(db, workspace_id, connector_key)
    if connector is None:
        return CodebaseRefusal(STATE_NEEDS_CONFIGURATION, REASON_NO_REPOSITORY_SOURCE, candidate)
    scope = dict(connector.scope or {})
    bound_head = str(binding.get("head_commit") or "")
    if SyncCursor.load(connector.cursor).pass_open:
        return CodebaseRefusal(STATE_NEEDS_CONFIGURATION, REASON_SYNC_IN_PROGRESS, candidate)
    if scope.get(HEAD_COMMIT) != bound_head:
        return CodebaseRefusal(STATE_NEEDS_CONFIGURATION, REASON_NOT_SYNCED, candidate)
    return SessionRepositoryTarget(
        connector_id=connector.id,
        connector_key=connector_key,
        head_commit=bound_head,
        head_dirty=binding.get("head_dirty") is True,
        head_pushed=binding.get("head_pushed") is True,
    )


__all__ = ["SessionRepositoryTarget", "session_repository_target"]
