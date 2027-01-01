"""``/api/v1/workspaces/{id}/work/me``: the person's own "you" choice for My work, served while a tracker offers it."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from ....db import get_db
from ....models import User
from ....services.access_control import require_visible_workspace
from ....services.auth import get_current_user
from ....services.linked_accounts.contract import LinkedAccountError
from ....services.linked_accounts.work_me import tracker_choice

router = APIRouter(prefix="/api/v1/workspaces/{workspace_id}/work/me", tags=["work"])
_tracker = tracker_choice()


async def _member(db: AsyncSession, user: User, workspace_id: str) -> None:
    await require_visible_workspace(db, user.id, workspace_id)


def _refused(error: LinkedAccountError) -> HTTPException:
    return HTTPException(status_code=error.status, detail={"code": error.code, "message": error.message})


if _tracker is not None:
    class Choice(BaseModel):
        source_type: str = Field(default=_tracker.SOURCE_TYPE, max_length=20)
        account_id: str = Field(min_length=1, max_length=220)

    @router.get("")
    async def get_me(workspace_id: str, current_user: User = Depends(get_current_user),
                     db: AsyncSession = Depends(get_db)):
        await _member(db, current_user, workspace_id)
        return await _tracker.read_me(db, current_user, workspace_id)

    @router.put("")
    async def put_me(workspace_id: str, body: Choice, current_user: User = Depends(get_current_user),
                     db: AsyncSession = Depends(get_db)):
        await _member(db, current_user, workspace_id)
        if body.source_type != _tracker.SOURCE_TYPE:
            raise HTTPException(status_code=422, detail={"code": "unsupported_source",
                                                         "message": f"Only {_tracker.SOURCE_TYPE}."})
        try:
            view = await _tracker.choose_me(db, current_user, workspace_id, body.account_id)
        except LinkedAccountError as error:
            await db.rollback()
            raise _refused(error) from error
        await db.commit()
        return view

    @router.delete("")
    async def delete_me(workspace_id: str, current_user: User = Depends(get_current_user),
                        db: AsyncSession = Depends(get_db)):
        await _member(db, current_user, workspace_id)
        try:
            view = await _tracker.clear_me(db, current_user, workspace_id)
        except LinkedAccountError as error:
            raise _refused(error) from error
        await db.commit()
        return view
