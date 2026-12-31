"""Auto-extracted router module: panel_connectors."""

from functools import partial

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.admin.admin_panel import (
    ConnectorSaveRequest,
    DatabaseConnectorRequest,
    DatabaseConnectorUpdateRequest,
    DatabaseQueryToolRequest,
    DatabaseQueryToolUpdateRequest,
)
from app.services.database_tool import query_tool_admin

from ...db import get_db
from ...services import connector_test_service, database_tool_service
from ...services.access_control import require_existing_workspace
from ...services.admin.connector import admin_connector_service, connector_tool_catalog
from ...services.admin.project.named_connection_workspaces import with_workspace_connection_counts
from ...services.agent_mode import list_agent_modes, serialize_agent_mode
from ..panel_payloads import serialize_connector
from ..route_security import require_admin_api

router = APIRouter()


@router.get("/chat/api/panel/connectors")
async def panel_list_connectors(request: Request, db: AsyncSession = Depends(get_db)):
    await require_admin_api(request, db)
    connectors = await admin_connector_service.list_connectors(db, serialize_connector=serialize_connector)
    return JSONResponse(await with_workspace_connection_counts(db, connectors))


@router.get("/chat/api/panel/tool-catalog")
async def panel_list_tool_catalog(request: Request, db: AsyncSession = Depends(get_db)):
    await require_admin_api(request, db)
    return JSONResponse(await connector_tool_catalog.list_tool_catalog_payload(db))


@router.get("/chat/api/panel/database-connectors")
async def panel_list_database_connectors(request: Request, db: AsyncSession = Depends(get_db)):
    await require_admin_api(request, db)
    return JSONResponse(await database_tool_service.list_database_connectors(db))


@router.post("/chat/api/panel/database-connectors")
async def panel_create_database_connector(
    payload: DatabaseConnectorRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    admin = await require_admin_api(request, db)
    await require_existing_workspace(db, admin.id, payload.project_id)
    return JSONResponse(
        await database_tool_service.create_database_connector(
            db,
            payload=payload.model_dump(exclude_none=True),
        )
    )


@router.put("/chat/api/panel/database-connectors/{connector_id}")
async def panel_update_database_connector(
    connector_id: str,
    payload: DatabaseConnectorUpdateRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    admin = await require_admin_api(request, db)
    await require_existing_workspace(db, admin.id, payload.project_id)
    return JSONResponse(
        await database_tool_service.update_database_connector(
            db, connector_id=connector_id, payload=payload.model_dump(exclude_none=True)
        )
    )


@router.post("/chat/api/panel/database-connectors/{connector_id}/test")
async def panel_test_database_connector(connector_id: str, request: Request, db: AsyncSession = Depends(get_db)):
    await require_admin_api(request, db)
    from app.services.database_tool.health import test_and_record_database

    result = await test_and_record_database(db, connector_id, probe=database_tool_service.test_database_connector)
    await db.commit()
    return JSONResponse(result)


@router.delete("/chat/api/panel/database-connectors/{connector_id}")
async def panel_delete_database_connector(connector_id: str, request: Request, db: AsyncSession = Depends(get_db)):
    """Audited; releases the stored password/DSN (automation V4)."""
    user = await require_admin_api(request, db)
    from ...services.database_tool.lifecycle import remove_database

    return JSONResponse(await remove_database(db, connector_id=connector_id, actor_user_id=user.id))


@router.get("/chat/api/panel/database-query-runs")
async def panel_recent_database_queries(request: Request, limit: int = 20, db: AsyncSession = Depends(get_db)):
    from ...services.database_tool.lifecycle import recent_query_runs

    await require_admin_api(request, db)
    return JSONResponse(await recent_query_runs(db, limit=limit))


@router.get("/chat/api/panel/database-tools")
async def panel_list_database_tools(request: Request, db: AsyncSession = Depends(get_db)):
    await require_admin_api(request, db)
    return JSONResponse(await query_tool_admin.list_database_query_tools(db))


@router.post("/chat/api/panel/database-tools")
async def panel_create_database_tool(
    payload: DatabaseQueryToolRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    admin = await require_admin_api(request, db)
    await require_existing_workspace(db, admin.id, payload.project_id)
    return JSONResponse(
        await query_tool_admin.create_database_query_tool(
            db,
            payload=payload.model_dump(exclude_none=True),
        )
    )


@router.put("/chat/api/panel/database-tools/{tool_id}")
async def panel_update_database_tool(
    tool_id: str,
    payload: DatabaseQueryToolUpdateRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    admin = await require_admin_api(request, db)
    await require_existing_workspace(db, admin.id, payload.project_id)
    return JSONResponse(
        await query_tool_admin.update_database_query_tool(
            db,
            tool_id=tool_id,
            payload=payload.model_dump(exclude_none=True),
        )
    )


@router.delete("/chat/api/panel/database-tools/{tool_id}")
async def panel_delete_database_tool(tool_id: str, request: Request, db: AsyncSession = Depends(get_db)):
    admin = await require_admin_api(request, db)
    return JSONResponse(await query_tool_admin.delete_database_query_tool(db, tool_id=tool_id, actor_user_id=admin.id))


@router.get("/chat/api/panel/modes")
async def panel_list_run_modes(request: Request, db: AsyncSession = Depends(get_db)):
    """The shipped run modes, read only: Actions and webhooks label their runs with one."""
    await require_admin_api(request, db)
    return JSONResponse([serialize_agent_mode(mode) for mode in list_agent_modes()])


@router.put("/chat/api/panel/connectors/{tool_name}")
async def panel_save_connector(
    tool_name: str,
    payload: ConnectorSaveRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    user = await require_admin_api(request, db)
    return JSONResponse(
        await admin_connector_service.save_connector(
            db,
            tool_name=tool_name,
            payload=payload.model_dump(exclude_none=True),
            serialize_connector=serialize_connector,
            owner_id=user.id,
        )
    )


@router.post("/chat/api/panel/connectors/{tool_name}/test")
async def panel_test_connector(tool_name: str, request: Request, db: AsyncSession = Depends(get_db)):
    await require_admin_api(request, db)
    return JSONResponse(
        await admin_connector_service.test_connector(
            db,
            tool_name=tool_name,
            run_connection_test=partial(connector_test_service.run_connector_connection_test, db=db, scope_check=True),
        )
    )


@router.get("/chat/api/panel/connectors/{tool_name}/health-log")
async def panel_connector_health_log(
    tool_name: str,
    request: Request,
    limit: int = 20,
    db: AsyncSession = Depends(get_db),
):
    await require_admin_api(request, db)
    return JSONResponse(
        await admin_connector_service.list_connector_health_history(
            db,
            tool_name=tool_name,
            limit=limit,
        )
    )


@router.delete("/chat/api/panel/connectors/{tool_name}")
async def panel_delete_connector(
    tool_name: str, request: Request, confirm_name: str = "", db: AsyncSession = Depends(get_db)
):
    """Refused while anything uses the connector; the caller repeats its name (automation V2)."""
    user = await require_admin_api(request, db)
    from ...services.admin.connector.connector_lifecycle import guarded_delete_connector

    return JSONResponse(
        await guarded_delete_connector(db, tool_name=tool_name, confirm_name=confirm_name, actor_user_id=user.id)
    )


