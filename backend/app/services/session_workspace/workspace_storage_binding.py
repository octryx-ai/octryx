"""The storage a session's workspace was first mirrored to, recorded once in the session's metadata."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Session
from ..session_contracts.metadata import get_session_metadata
from ..session_contracts.workspace_objects import SessionWorkspaceStorageConfig
from .workspace_storage import SESSION_WORKSPACE_STORAGE_METADATA_KEY, set_session_workspace_storage_metadata


def require_valid_metadata(session: Session) -> None:
    if session.metadata_ is not None and not isinstance(session.metadata_, dict):
        raise TypeError("Session metadata must be a mapping")  # recording the storage would replace the stored value


async def record_workspace_storage_once(
    db: AsyncSession, session: Session, config: SessionWorkspaceStorageConfig
) -> None:
    require_valid_metadata(session)
    if not isinstance(get_session_metadata(session).get(SESSION_WORKSPACE_STORAGE_METADATA_KEY), dict):
        set_session_workspace_storage_metadata(session, config)
        await db.flush()


__all__ = ["record_workspace_storage_once", "require_valid_metadata"]
