"""Chat session action and feedback routes; the rerun routes are included from ``chat_rerun_actions``."""

import logging
import traceback

from fastapi import APIRouter, Body, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.exceptions.api import ConflictError, ValidationError
from app.exceptions.base import NotFoundError
from app.schemas.admin.admin_panel import ChatRenameRequest, MessageFeedbackRequest

from ...db import get_db
from ...models import (
    Session as AgentSession,
)
from ...services.error_facts import error_text
from ...services.knowledge.memory.answer_feedback import SessionFeedbackRefusedError, submit_session_message_feedback
from ...services.run_admission.denials import workspace_required_detail
from ...services.session.feedback import load_feedback_target
from ...services.session_contracts.titles import apply_user_title
from ..chat.state import build_chat_state
from ..chat.task_generation import generate_task_from_chat
from ..route_security import require_active_api_principal
from .chat_message_corrections import router as chat_message_corrections_router
from .chat_rerun_actions import router as chat_rerun_actions_router

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/chat/api/sessions/{session_id}/rename")
async def chat_rename_session_api(
    session_id: str,
    request: Request,
    payload: ChatRenameRequest = Body(...),
    db: AsyncSession = Depends(get_db),
):
    user = await require_active_api_principal(request, db)
    session = (
        await db.execute(select(AgentSession).where(AgentSession.id == session_id, AgentSession.user_id == user.id))
    ).scalar_one_or_none()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    metadata = dict(session.metadata_ or {})
    if apply_user_title(metadata, payload.title):
        session.metadata_ = metadata
        await db.commit()

    state = await build_chat_state(db, user=user, session_id=session.id)
    return JSONResponse(state)


async def _require_chat_workspace(db: AsyncSession, *, session_id: str, user_id: str) -> None:
    # Refused before the model is called. A foreign or unknown chat is left to the generation, which reports it missing.
    row = (
        await db.execute(
            select(AgentSession.project_id).where(AgentSession.id == session_id, AgentSession.user_id == user_id)
        )
    ).one_or_none()
    if row is not None and not row.project_id:
        raise HTTPException(
            status_code=409,
            detail=workspace_required_detail("This chat has no Workspace. Choose one before generating an Action."),
        )


def _failure_location(exc: BaseException) -> str:
    # Code locations only: a formatted traceback ends in the exception text, which can carry SQL and its parameters.
    frames = traceback.extract_tb(exc.__traceback__)
    return " > ".join(f"{frame.filename}:{frame.lineno} {frame.name}" for frame in frames)


@router.post("/chat/api/sessions/{session_id}/generate-task")
async def chat_generate_task(
    session_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    try:
        user = await require_active_api_principal(request, db)
        await _require_chat_workspace(db, session_id=session_id, user_id=user.id)
        task = await generate_task_from_chat(db, session_id=session_id, user=user)
        return JSONResponse(
            {"task_id": task.id, "task_name": task.name, "task_url": f"/admin/tasks?task_id={task.id}"}
        )
    except HTTPException:
        raise
    except Exception as exc:
        failure = error_text("chat_task_generation_failed", exc)
        logger.error("%s at %s", failure, _failure_location(exc))
        raise HTTPException(status_code=500, detail=failure) from None


@router.post("/chat/api/sessions/{session_id}/messages/{message_id}/feedback")
async def chat_message_feedback_api(
    session_id: str,
    message_id: str,
    request: Request,
    payload: MessageFeedbackRequest = Body(...),
    db: AsyncSession = Depends(get_db),
):
    user = await require_active_api_principal(request, db)
    try:
        await submit_session_message_feedback(
            db,
            load_target=load_feedback_target,
            session_id=session_id,
            message_id=message_id,
            rating=payload.rating,
            liked=payload.liked,
            disliked=payload.disliked,
            aspects=payload.aspects,
            user_id=user.id,
        )
    except SessionFeedbackRefusedError as exc:
        raise HTTPException(status_code=exc.http_status, detail=str(exc)) from exc
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ConflictError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    state = await build_chat_state(db, user=user, session_id=session_id)
    return JSONResponse(state)


router.include_router(chat_message_corrections_router)
router.include_router(chat_rerun_actions_router)
