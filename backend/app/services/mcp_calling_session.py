"""The session behind an MCP call: the person's own chat or launcher session in the call's Workspace, else none."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from ..models import Session, User
from .mcp_governed_caller import McpCaller
from .session_contracts.gateway_session import bound_gateway_session


async def calling_session(db: AsyncSession, caller: McpCaller, user: User, workspace_id: str) -> Session | None:
    # A refused chat never falls back to the launcher key.
    if caller.chat_session_id:
        chat = await db.get(Session, caller.chat_session_id)
        owned = chat is not None and chat.user_id == user.id and chat.project_id == workspace_id
        return chat if owned else None
    if not caller.session_key:
        return None
    return await bound_gateway_session(db, user_id=user.id, workspace_id=workspace_id, session_key=caller.session_key)


__all__ = ["calling_session"]
