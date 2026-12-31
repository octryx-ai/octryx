"""``/chat/api/send``: a repeated send (same ``idempotency_key``) answers its thread and starts nothing."""

from __future__ import annotations

from typing import Any

from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import User
from ...services.session.send_idempotency import find_idempotent_send_session
from .turn_ack import build_chat_turn_ack_state

__all__ = ["repeated_send_response"]


async def repeated_send_response(db: AsyncSession, *, user: User, payload: Any) -> JSONResponse | None:
    session = await find_idempotent_send_session(
        db, user_id=user.id, idempotency_key=payload.idempotency_key, session_id=payload.session_id or ""
    )
    if session is None:
        return None
    state = await build_chat_turn_ack_state(
        db,
        user=user,
        session=session,
        runtime_target_id=payload.runtime_target_id,
        thinking_level=payload.thinking_level or "light",
        agent_id=payload.agent_id,
    )
    return JSONResponse(state)
