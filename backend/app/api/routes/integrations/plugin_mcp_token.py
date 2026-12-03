"""A Workspace admin replaces the MCP token of an image plugin's activation; the answer is the only time it shows."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from ....db import get_db
from ....models import User
from ....models.runtime.plugin_install import SCOPE_WORKSPACE, STATUS_ACTIVE
from ....schemas.core.workspace_ref import WorkspaceId
from ....services.auth import get_current_user
from ....services.plugins import install as service
from ....services.plugins.mcp_credential import declares_mcp, issue_token
from ....services.workspace_authorization import authorize_workspace

router = APIRouter(prefix="/api/v1/plugins", tags=["plugins"])
NOT_FOUND = {"code": "plugin_not_active", "message": "This plugin with MCP servers is not on in this Workspace."}


class InWorkspace(BaseModel):
    workspace_id: WorkspaceId = Field(min_length=1, max_length=36)


@router.post("/available/{plugin_key}/mcp-token", status_code=201)
async def rotate_mcp_token(plugin_key: str, body: InWorkspace, user: User = Depends(get_current_user),
                           db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    await authorize_workspace(db, current_user=user, workspace_id=body.workspace_id, require_author=True,
                              not_found_detail=NOT_FOUND)
    row = await service.installed_here(db, plugin_key, SCOPE_WORKSPACE, body.workspace_id)
    if row is None or row.status != STATUS_ACTIVE or not declares_mcp(row):
        raise HTTPException(status_code=404, detail=NOT_FOUND)
    token = await issue_token(db, row, user.id)
    await db.commit()
    return {"install_id": row.id, "plugin": plugin_key, "mcp_token": token}


__all__ = ["router"]
