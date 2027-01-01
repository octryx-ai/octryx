"""Chat sidebar list: group pages and server-side search."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.web.route_security import require_active_api_principal

from ...db import get_db
from ..chat.thread_group_page import (
    CHAT_THREAD_GROUP_PAGE_SIZE,
    build_archived_thread_page,
    build_thread_group_page,
    build_thread_search_groups,
)

router = APIRouter()


@router.get("/chat/api/thread-groups")
async def chat_thread_group_page_api(
    request: Request,
    project_id: str = "",
    offset: int = 0,
    limit: int = CHAT_THREAD_GROUP_PAGE_SIZE,
    q: str = "",
    db: AsyncSession = Depends(get_db),
):
    user = await require_active_api_principal(request, db)
    page = await build_thread_group_page(
        db, user=user, project_id=project_id, offset=offset, limit=limit, query=q[:200]
    )
    return JSONResponse(page)


@router.get("/chat/api/thread-groups/search")
async def chat_thread_search_api(
    request: Request,
    q: str = "",
    limit: int = CHAT_THREAD_GROUP_PAGE_SIZE,
    db: AsyncSession = Depends(get_db),
):
    user = await require_active_api_principal(request, db)
    query = q.strip()[:200]
    if not query:
        return JSONResponse({"query": "", "groups": []})
    groups = await build_thread_search_groups(db, user=user, query=query, limit=limit)
    return JSONResponse({"query": query, "groups": groups})


@router.get("/chat/api/threads/archived")
async def chat_archived_threads_api(
    request: Request,
    offset: int = 0,
    limit: int = 50,
    db: AsyncSession = Depends(get_db),
):
    """Archived chats, newest activity first, for the sidebar's archived view (Restore)."""
    user = await require_active_api_principal(request, db)
    return JSONResponse(await build_archived_thread_page(db, user=user, offset=offset, limit=limit))
