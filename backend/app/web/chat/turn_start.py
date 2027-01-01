"""``/chat/api`` HTTP adapter of a turn start (``services/session/turn_start``): its request and its refusals."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from ...db import async_session_factory
from ...models import Session as AgentSession
from ...models import User
from ...services.agent_mode import DEFAULT_AGENT_MODE_KEY
from ...services.knowledge.turn_captures import capture_completed_turn
from ...services.secure_work.coding.coding_pipeline_session_sync import fail_pipeline_runs_for_session
from ...services.session.turn_start import load_prepared_session, start_turn
from ...services.session_contracts.turn_refusals import TurnRefusal
from ...services.session_contracts.turn_request import TurnRequest

__all__ = ["chat_refusal_http_exception", "chat_turn_request", "start_chat_turn"]


def chat_refusal_http_exception(refusal: TurnRefusal) -> HTTPException:
    return HTTPException(status_code=refusal.http_status, detail=refusal.detail)


def chat_turn_request(
    *,
    user_id: str,
    prompt: str,
    session_id: str | None = "",
    project_id: str | None = "",
    runtime_target_id: str | None = "",
    agent_id: str | None = "",
    agent_type: str = DEFAULT_AGENT_MODE_KEY,
    workflow_key: str = "",
    workflow_decisions: dict[str, str] | None = None,
    project_id_explicit: bool = False,
    runtime_target_id_explicit: bool = False,
    thinking_level_explicit: bool = False,
    thinking_level: str = "light",
    idempotency_key: str | None = None,
    session_metadata_patch: dict[str, Any] | None = None,
) -> TurnRequest:
    return TurnRequest(
        user_id=user_id,
        prompt=prompt,
        session_id=session_id or "",
        project_id=project_id or "",
        runtime_target_id=runtime_target_id or "",
        agent_id=agent_id or "",
        agent_type=agent_type,
        workflow_key=workflow_key or "",
        workflow_decisions=workflow_decisions,
        agent_type_explicit=False,
        project_id_explicit=project_id_explicit,
        runtime_target_id_explicit=runtime_target_id_explicit,
        thinking_level_explicit=thinking_level_explicit,
        thinking_level=thinking_level,
        idempotency_key=idempotency_key,
        session_metadata_patch=session_metadata_patch or {},
    )


async def start_chat_turn(
    db: AsyncSession, *, user: User, session_factory: Any = None, **request_fields: Any
) -> AgentSession:
    started = await start_turn(
        chat_turn_request(user_id=user.id, **request_fields),
        session_factory=session_factory or async_session_factory,
        on_turn_unfinished=fail_pipeline_runs_for_session,
        on_turn_completed=capture_completed_turn,
    )
    if isinstance(started, TurnRefusal):
        raise chat_refusal_http_exception(started)
    session = await load_prepared_session(db, started)
    if session is None:
        raise HTTPException(status_code=500, detail="Prepared session could not be reloaded")
    return session
