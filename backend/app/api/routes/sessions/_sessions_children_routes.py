from typing import Any

from fastapi import APIRouter, Body, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from ....db import get_db
from ....models import User
from ....services.auth import get_current_user
from ....services.session.children.panel import cancel_from_panel, children_panel, panel_session_ids

router = APIRouter()


@router.get("/{session_id}/children")
async def get_session_children(session_id: str, current_user: User = Depends(get_current_user),
                               db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    return await children_panel(db, session_id=session_id, user_id=current_user.id)


@router.post("/{session_id}/children/cancel")
async def post_session_children_cancel(session_id: str, body: dict[str, Any] = Body(default={}),
                                       current_user: User = Depends(get_current_user),
                                       db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    return await cancel_from_panel(db, session_id=session_id, user_id=current_user.id,
                                   session_ids=panel_session_ids(body))
