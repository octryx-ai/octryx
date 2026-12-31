"""Auto-extracted router module: panel_connectors."""


from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_db
from app.services.secure_work.intake.errors import IntakeSourceError, source_error
from app.web.route_security import require_admin_api

router = APIRouter()


@router.get("/chat/api/panel/connectors/servicenow/limit-values")
async def panel_servicenow_limit_values(request: Request, table: str = "incident", db: AsyncSession = Depends(get_db)):
    """Groups and services of the global connection's last records (read-only suggestions for its limit)."""
    await require_admin_api(request, db)
    from app.services.secure_work.servicenow.known_values import known_values
    from app.services.secure_work.servicenow.source import connector_config

    try:
        return JSONResponse(await known_values(await connector_config(db, None), limited=False, table=table))
    except IntakeSourceError as error:
        raise source_error(error) from None
