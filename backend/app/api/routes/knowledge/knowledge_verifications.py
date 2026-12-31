"""Workspace review of confirmed statement corrections. Drafts never appear here."""
from __future__ import annotations

from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from ....db import get_db
from ....models import User
from ....services.auth import get_current_user
from ....services.knowledge.corrections.cited_evidence import resolved_answer
from ....services.knowledge.memory import verification
from .knowledge_feedback import _authorized_reviewer

router = APIRouter(prefix="/api/v1/workspaces/{workspace_id}/knowledge/verifications", tags=["workspace-knowledge"])


class Review(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: str = Field(min_length=1, max_length=128)
    action: Literal["claim", "verify", "retire"]
    valid_until: date | None = None


class Check(BaseModel):
    model_config = ConfigDict(extra="forbid")
    answer: str = Field(min_length=1, max_length=100_000)


async def _reviewer(workspace_id: str, response: Response, db: AsyncSession = Depends(get_db),
                    current_user: User = Depends(get_current_user)):
    response.headers["Cache-Control"] = "private, no-store"
    return await _authorized_reviewer(db, current_user, workspace_id)


@router.get("")
async def list_verifications(cursor: int = Query(0, ge=0, le=1000000), auth=Depends(_reviewer),
                             db: AsyncSession = Depends(get_db)):
    return await verification.list_cases(db, auth, cursor)


@router.get("/{case_id}/evidence")
async def compare_evidence(case_id: str, auth=Depends(_reviewer), db: AsyncSession = Depends(get_db)):
    case = await verification.get_case(db, auth, case_id)
    if not case:
        raise HTTPException(404, "Verification not found")
    return case.evidence()


@router.post("/{case_id}/review")
async def review_correction(case_id: str, payload: Review, auth=Depends(_reviewer), db: AsyncSession = Depends(get_db)):
    case = await verification.get_case(db, auth, case_id, lock=True)
    if not case:
        raise HTTPException(404, "Verification not found")
    try:
        updated = await verification.review(db, auth, case, **payload.model_dump())
        await db.commit()
        return updated
    except verification.ReviewConflictError:
        await db.rollback()
        raise HTTPException(409, "Review changed or unavailable. Reload and check the evidence.") from None


@router.post("/{case_id}/check")
async def check_correction(case_id: str, payload: Check, auth=Depends(_reviewer), db: AsyncSession = Depends(get_db)):
    case = await verification.get_case(db, auth, case_id)
    if not case:
        raise HTTPException(404, "Verification not found")
    if case.reason != "current":
        raise HTTPException(409, "Review the evidence first")
    return {"state": case.check(await resolved_answer(db, auth, payload.answer, case.key))}
