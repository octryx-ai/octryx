"""Settings › Workspace › Integrations: other applications' principals in this Workspace and their keys."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from ....db import get_db
from ....models import User
from ....services.auth import get_current_user
from ....services.workspace_integrations import (
    INTEGRATION_SCOPES,
    create_integration,
    delete_integration,
    issue_key,
    list_integrations,
    new_callback_secret,
    revoke_key,
    rotate_key,
    set_action_grant,
    update_integration,
)

router = APIRouter(prefix="/api/v1/workspaces/{workspace_id}/integrations", tags=["workspace-integrations"])


class IntegrationCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    scopes: list[str] = Field(default_factory=list)


class IntegrationUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    scopes: list[str] | None = None
    callback_hosts: list[str] | None = None
    daily_cost_cap_usd: float | None = None


class IntegrationKeyCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    expires_at: datetime | None = None


@router.get("")
async def get_integrations(workspace_id: str, user: User = Depends(get_current_user),
                           db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    return {"items": await list_integrations(db, user, workspace_id), "scopes": sorted(INTEGRATION_SCOPES)}


@router.post("", status_code=201)
async def post_integration(workspace_id: str, body: IntegrationCreate, user: User = Depends(get_current_user),
                           db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    return await create_integration(db, user, workspace_id, name=body.name, scopes=body.scopes)


@router.patch("/{integration_id}")
async def patch_integration(workspace_id: str, integration_id: str, body: IntegrationUpdate,
                            user: User = Depends(get_current_user),
                            db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    sent = body.model_fields_set
    return await update_integration(db, user, workspace_id, integration_id, name=body.name, scopes=body.scopes,
                                    callback_hosts=body.callback_hosts, daily_cost_cap_usd=body.daily_cost_cap_usd,
                                    clear_cost_cap="daily_cost_cap_usd" in sent and body.daily_cost_cap_usd is None)


@router.post("/{integration_id}/callback-secret", status_code=201)
async def post_callback_secret(workspace_id: str, integration_id: str, user: User = Depends(get_current_user),
                               db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    return await new_callback_secret(db, user, workspace_id, integration_id)


@router.delete("/{integration_id}")
async def remove_integration(workspace_id: str, integration_id: str, user: User = Depends(get_current_user),
                             db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    await delete_integration(db, user, workspace_id, integration_id)
    return {"id": integration_id, "deleted": True}


@router.post("/{integration_id}/keys", status_code=201)
async def post_key(workspace_id: str, integration_id: str, body: IntegrationKeyCreate,
                   user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    return await issue_key(db, user, workspace_id, integration_id, name=body.name, expires_at=body.expires_at)


@router.post("/{integration_id}/keys/{key_id}/rotate", status_code=201)
async def post_key_rotation(workspace_id: str, integration_id: str, key_id: str,
                            user: User = Depends(get_current_user),
                            db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    return await rotate_key(db, user, workspace_id, integration_id, key_id)


@router.delete("/{integration_id}/keys/{key_id}")
async def delete_key(workspace_id: str, integration_id: str, key_id: str, user: User = Depends(get_current_user),
                     db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    return await revoke_key(db, user, workspace_id, integration_id, key_id)


@router.put("/{integration_id}/actions/{task_id}")
async def put_action_grant(workspace_id: str, integration_id: str, task_id: str,
                           user: User = Depends(get_current_user),
                           db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    return await set_action_grant(db, user, workspace_id, integration_id, task_id, granted=True)


@router.delete("/{integration_id}/actions/{task_id}")
async def delete_action_grant(workspace_id: str, integration_id: str, task_id: str,
                              user: User = Depends(get_current_user),
                              db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    return await set_action_grant(db, user, workspace_id, integration_id, task_id, granted=False)
