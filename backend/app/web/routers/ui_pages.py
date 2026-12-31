"""Server-rendered admin pages that have no SPA replacement yet: settings and the live call monitor."""

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_db
from app.web.context import templates
from app.web.cookie_principal import require_active_page_principal
from app.web.login_redirect import login_redirect
from app.web.settings_page import build_settings_context

router = APIRouter()


@router.get("/settings", response_class=HTMLResponse)
async def settings_page(request: Request, db: AsyncSession = Depends(get_db)):
    try:
        user = await require_active_page_principal(request, db)
    except HTTPException:
        return login_redirect(request)

    context = await build_settings_context(request, db, user=user)
    return templates.TemplateResponse(request, "settings.html", context)


@router.get("/calls", response_class=HTMLResponse)
async def calls_monitor_page(request: Request, db: AsyncSession = Depends(get_db)):
    """Live call monitoring/debugging page."""
    try:
        user = await require_active_page_principal(request, db)
    except HTTPException:
        return login_redirect(request)
    return templates.TemplateResponse(request, "calls.html", {"user": user})
