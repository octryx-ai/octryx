"""Chat routes for correcting an answer; included from ``chat_sessions_actions``."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from ...db import get_db
from ...schemas.operations.answer_correction import (
    CorrectionCheckRequest,
    CorrectionCheckResponse,
    CorrectionConfirmRequest,
    CorrectionCreateRequest,
    CorrectionEvidenceResponse,
    CorrectionListResponse,
    CorrectionResponse,
)
from ...services.knowledge.corrections import service
from ...services.knowledge.corrections.contract import CorrectionRefusedError
from ..route_security import require_active_api_principal

router = APIRouter()

_BASE = "/chat/api/sessions/{session_id}/messages/{message_id}/corrections"


@contextmanager
def _refusals_as_http() -> Iterator[None]:
    try:
        yield
    except CorrectionRefusedError as refused:
        raise HTTPException(
            status_code=refused.http_status, detail={"code": refused.reason, "message": refused.message}
        ) from None


@router.get(_BASE, response_model=CorrectionListResponse, response_model_exclude_defaults=True)
async def chat_corrections_list(
    session_id: str, message_id: str, request: Request, response: Response, db: AsyncSession = Depends(get_db)
):
    user = await require_active_api_principal(request, db)
    response.headers["Cache-Control"] = "no-store"
    with _refusals_as_http():
        answer = await service.open_answer(db, user=user, session_id=session_id, message_id=message_id)
        return await service.list_corrections(db, answer)


@router.get(f"{_BASE}/evidence", response_model=CorrectionEvidenceResponse)
async def chat_corrections_evidence(
    session_id: str,
    message_id: str,
    request: Request,
    response: Response,
    key: str = Query(min_length=1, max_length=128),
    db: AsyncSession = Depends(get_db),
):
    user = await require_active_api_principal(request, db)
    response.headers["Cache-Control"] = "no-store"
    with _refusals_as_http():
        answer = await service.open_answer(db, user=user, session_id=session_id, message_id=message_id)
        return await service.evidence_snippet(db, answer, key)


@router.post(_BASE, response_model=CorrectionResponse, response_model_exclude_defaults=True)
async def chat_correction_create(
    session_id: str,
    message_id: str,
    request: Request,
    payload: CorrectionCreateRequest = Body(...),
    db: AsyncSession = Depends(get_db),
):
    user = await require_active_api_principal(request, db)
    with _refusals_as_http():
        answer = await service.open_answer(
            db, user=user, session_id=session_id, message_id=message_id, for_write=True
        )
        return await service.create_draft(
            db,
            answer,
            quote=payload.quote,
            correction=payload.correction,
            evidence_key=payload.evidence_key,
            answer_hash=payload.answer_hash,
            category=payload.category,
        )


@router.post(
    f"{_BASE}/{{correction_id}}/confirm", response_model=CorrectionResponse, response_model_exclude_defaults=True
)
async def chat_correction_confirm(
    session_id: str,
    message_id: str,
    correction_id: str,
    request: Request,
    payload: CorrectionConfirmRequest = Body(...),
    db: AsyncSession = Depends(get_db),
):
    user = await require_active_api_principal(request, db)
    with _refusals_as_http():
        answer = await service.open_answer(
            db, user=user, session_id=session_id, message_id=message_id, for_write=True
        )
        return await service.confirm_correction(db, answer, correction_id)


@router.post(f"{_BASE}/{{correction_id}}/check", response_model=CorrectionCheckResponse)
async def chat_correction_check(
    session_id: str,
    message_id: str,
    correction_id: str,
    request: Request,
    payload: CorrectionCheckRequest = Body(...),
    db: AsyncSession = Depends(get_db),
):
    user = await require_active_api_principal(request, db)
    with _refusals_as_http():
        answer = await service.open_answer(db, user=user, session_id=session_id, message_id=message_id)
        return await service.check_candidate(db, answer, correction_id, candidate=payload.answer)
