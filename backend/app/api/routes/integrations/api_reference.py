"""The API reference (OpenAPI and its page), for signed-in callers only."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import HTMLResponse, JSONResponse

from ....models import User
from ....services.auth import get_current_user

router = APIRouter(tags=["api-reference"])
OPENAPI_PATH = "/api/v1/openapi.json"


@router.get(OPENAPI_PATH, include_in_schema=False)
async def openapi_document(request: Request, _user: User = Depends(get_current_user)) -> JSONResponse:
    return JSONResponse(request.app.openapi(), headers={"Cache-Control": "private, no-store"})


@router.get("/api/v1/docs", include_in_schema=False)
async def api_reference_page(request: Request, _user: User = Depends(get_current_user)) -> HTMLResponse:
    return get_swagger_ui_html(openapi_url=OPENAPI_PATH, title=f"{request.app.title} API")
