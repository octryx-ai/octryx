"""Check the current device grant before a workflow push. Only an explicit approval permits the save."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from ....db import get_db
from ....services.data_access import as_viewer
from ....services.workflow_runs.wip_permission import STATE_REASONS, wip_permission
from .device_session_state import _device, _viewer

router = APIRouter(tags=["device-wip-permission"])
PATH = "/api/v1/devices/jobs/{job_id}/wip-permission"
_NO_STORE = {"cache-control": "no-store"}  # the answer holds only for the moment it was asked


@router.get(PATH)
async def get_wip_permission(job_id: str, request: Request, db: AsyncSession = Depends(get_db)) -> JSONResponse:
    device = await _device(request, db)
    viewer = await _viewer(db, device) if device is not None else None
    permission = None
    if device is not None and viewer is not None:
        with as_viewer(viewer):
            permission = await wip_permission(db, device, job_id)
    if permission is None:
        return JSONResponse({"allowed": False, "reason": "device_job_not_found"}, status_code=404, headers=_NO_STORE)
    if not permission.allowed:
        return JSONResponse({"allowed": False, "reason": permission.reason}, headers=_NO_STORE,
                            status_code=409 if permission.reason in STATE_REASONS else 403)
    return JSONResponse({"allowed": True, "workflow_run_id": permission.workflow_run_id,
                         "turn_id": permission.turn_id}, headers=_NO_STORE)


__all__ = ["router"]
