"""Auto-extracted router module: panel_connectors."""


from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_db
from app.models import User
from app.schemas.admin.admin_panel import (
    GitHubRepositoryCreateRequest,
)
from app.services.access_control import require_existing_workspace
from app.services.github_connector import service as github_connector_service
from app.web.route_security import require_admin_api

router = APIRouter()


@router.get("/chat/api/panel/connectors/github/repositories")
async def panel_list_github_connector_repositories(
    _admin: User = Depends(require_admin_api),
    limit: int = 50,
    db: AsyncSession = Depends(get_db),
):
    return JSONResponse(await github_connector_service.list_github_connector_repositories(db, limit=limit))


@router.post("/chat/api/panel/connectors/github/repositories")
async def panel_create_github_connector_repository(
    payload: GitHubRepositoryCreateRequest,
    admin: User = Depends(require_admin_api),
    db: AsyncSession = Depends(get_db),
):
    await require_existing_workspace(db, admin.id, payload.project_id)
    return JSONResponse(
        await github_connector_service.create_github_connector_repository(
            db,
            payload.model_dump(exclude_none=True),
        )
    )
