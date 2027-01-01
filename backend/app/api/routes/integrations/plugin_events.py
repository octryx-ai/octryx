"""Plugin events: a plugin active in a Workspace pushes signed events (no key, no person: the per-install HMAC is
the only credential); a Workspace admin issues the install's event secret, shown once."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from ....db import get_db
from ....models import AuditLog, PluginInstall, User
from ....models.runtime.plugin_install import STATUS_ACTIVE
from ....services.auth import get_current_user
from ....services.plugins.events_intake import MAX_BODY_BYTES, PluginEventRefusedError, accept
from ....services.plugins.events_secret import issue_secret
from ....services.workspace_authorization import authorize_workspace

router = APIRouter(prefix="/api/v1/plugin-events", tags=["plugin-events"])
NOT_FOUND = {"code": "unknown_install", "message": "No plugin install active in a Workspace takes events here."}


def _too_large() -> PluginEventRefusedError:
    return PluginEventRefusedError(413, "event_too_large", f"A plugin event is at most {MAX_BODY_BYTES // 1024} KB.")


async def _bounded(request: Request) -> bytes:
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > MAX_BODY_BYTES:
        raise _too_large()
    received = bytearray()
    async for chunk in request.stream():
        received.extend(chunk)
        if len(received) > MAX_BODY_BYTES:
            raise _too_large()
    return bytes(received)


@router.post("/{install_id}", status_code=202)
async def post_plugin_event(install_id: str, request: Request, db: AsyncSession = Depends(get_db)) -> Any:
    try:
        answer = await accept(db, install_id, request.headers, await _bounded(request))
    except PluginEventRefusedError as refused:
        await db.rollback()
        return JSONResponse(status_code=refused.status, content={"detail": refused.detail()})
    await db.commit()
    return answer


@router.post("/{install_id}/secret", status_code=201)
async def post_event_secret(install_id: str, user: User = Depends(get_current_user),
                            db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    # Rotation and delivery take their locks in the same order, installation before secret.
    install = await db.get(PluginInstall, install_id, with_for_update=True, populate_existing=True)
    if install is None or not install.workspace_id or install.status != STATUS_ACTIVE:
        raise HTTPException(status_code=404, detail=NOT_FOUND)
    await authorize_workspace(db, current_user=user, workspace_id=install.workspace_id, require_author=True,
                              not_found_detail=NOT_FOUND)
    secret = await issue_secret(db, install)
    db.add(AuditLog(user_id=user.id, action="plugin_install.event_secret_issued", resource_type="plugin_install",
                    resource_id=install.id, project_id=install.workspace_id, details={"plugin": install.plugin_key}))
    await db.commit()
    return {"install_id": install.id, "event_secret": secret}


__all__ = ["router"]
