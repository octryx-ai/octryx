"""Admin panel: the private-host allowlist for on-prem connections. Admin-only; a ``PUT`` is validated and audited, and
a refused entry stores nothing."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_db
from app.services.outbound_egress.private_hosts import (
    PrivateHostAllowlistError,
    read_private_host_allowlist,
    replace_private_host_entries,
)
from app.web.route_security import require_admin_api

router = APIRouter()


@router.get("/chat/api/panel/egress/private-hosts")
async def panel_get_private_hosts(request: Request, db: AsyncSession = Depends(get_db)):
    await require_admin_api(request, db)
    try:
        connections = await read_private_host_allowlist(db)
    except PrivateHostAllowlistError as refused:
        return JSONResponse(status_code=409, content={"detail": {"state": refused.reason}})
    return JSONResponse({"allowlistable": list(connections), "connections": connections})


@router.put("/chat/api/panel/egress/private-hosts/{connection}")
async def panel_put_private_hosts(
    connection: str,
    request: Request,
    payload: dict[str, Any] = Body(...),
    db: AsyncSession = Depends(get_db),
):
    admin = await require_admin_api(request, db)
    try:
        entries = await replace_private_host_entries(
            db, connection=connection, entries=payload.get("entries"), actor_user_id=admin.id
        )
    except PrivateHostAllowlistError as refused:
        await db.rollback()
        return JSONResponse(status_code=400, content={"detail": refused.detail()})
    await db.commit()
    return JSONResponse({"connection": connection, "entries": entries})
