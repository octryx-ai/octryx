"""Admin API of the custom REST connector; platform admins only."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from ...db import get_db
from ...services.rest_connector import connections, definitions
from ..route_security import require_admin_api

router = APIRouter()
BASE = "/chat/api/panel/rest-apis"


@router.get("/chat/api/panel/installed-connectors")
async def installed_connectors(request: Request, db: AsyncSession = Depends(get_db)):
    """Expose only capability flags for authenticated form choices."""
    from app.connector_registry import providers
    from app.web.route_security import require_active_api_principal

    await require_active_api_principal(request, db)
    native = [
        {"key": p.key, "label": p.label, "knowledge": bool(p.extension("knowledge.source") or p.knowledge),
         "tools": len(p.tools) if p.preset else 0}
        for p in providers().values() if p.preset or (p.extension("knowledge.source") or p.knowledge)
    ]
    return JSONResponse({"native": native}, headers={"Cache-Control": "private, no-store"})


@router.get("/chat/api/panel/connector-packages")
async def panel_connector_packages(request: Request, db: AsyncSession = Depends(get_db)):
    from app.connector_registry import packages, providers
    from app.tool_contracts.metadata import get_tool_definition_metadata

    await require_admin_api(request, db)
    native = [{
        "key": spec.key, "label": spec.label, "work": bool(spec.work), "knowledge": bool(spec.knowledge),
        "events": bool(spec.events), "mcp": list(spec.mcp),
        "tools": [{"name": name, "risk": get_tool_definition_metadata(name).risk} for _, name, _ in spec.tools],
    } for spec in providers().values()]
    external = [{
        "key": spec.key, "label": spec.label, "version": spec.version, "capabilities": spec.capabilities,
        "definition": spec.definition() if spec.routes else None,
        "knowledge": spec.knowledge.config(spec.key) if spec.knowledge else None,
        "mcp": [op.key for op in spec.operations if op.mcp],
    } for spec in packages().values()]
    return JSONResponse({"native": native, "packages": external})


@router.get(BASE)
async def panel_list_rest_apis(request: Request, db: AsyncSession = Depends(get_db)):
    await require_admin_api(request, db)
    return JSONResponse(await definitions.list_definitions(db))


@router.post(BASE)
async def panel_create_rest_api(request: Request, payload: dict[str, Any] = Body(...),
                                db: AsyncSession = Depends(get_db)):
    user = await require_admin_api(request, db)
    return JSONResponse(await definitions.create_definition(db, payload, actor_user_id=user.id))


@router.post(f"{BASE}/import")
async def panel_import_rest_api(request: Request, payload: dict[str, Any] = Body(...),
                                db: AsyncSession = Depends(get_db)):
    user = await require_admin_api(request, db)
    return JSONResponse(await definitions.import_definition(db, payload, actor_user_id=user.id))


@router.get(f"{BASE}/{{definition_id}}")
async def panel_get_rest_api(definition_id: str, request: Request, db: AsyncSession = Depends(get_db)):
    await require_admin_api(request, db)
    return JSONResponse(await definitions.get_definition(db, definition_id))


@router.put(f"{BASE}/{{definition_id}}")
async def panel_update_rest_api(definition_id: str, request: Request, payload: dict[str, Any] = Body(...),
                                db: AsyncSession = Depends(get_db)):
    await require_admin_api(request, db)
    return JSONResponse(await definitions.update_definition(db, definition_id, payload))


@router.delete(f"{BASE}/{{definition_id}}")
async def panel_delete_rest_api(definition_id: str, request: Request, db: AsyncSession = Depends(get_db)):
    await require_admin_api(request, db)
    return JSONResponse(await definitions.delete_definition(db, definition_id))


@router.post(f"{BASE}/{{definition_id}}/operations")
async def panel_add_rest_operation(definition_id: str, request: Request, payload: dict[str, Any] = Body(...),
                                   db: AsyncSession = Depends(get_db)):
    await require_admin_api(request, db)
    return JSONResponse(await definitions.add_operation(db, definition_id, payload))


@router.put(f"{BASE}/{{definition_id}}/operations/{{operation_id}}")
async def panel_update_rest_operation(definition_id: str, operation_id: str, request: Request,
                                      payload: dict[str, Any] = Body(...), db: AsyncSession = Depends(get_db)):
    await require_admin_api(request, db)
    return JSONResponse(await definitions.update_operation(db, definition_id, operation_id, payload))


@router.delete(f"{BASE}/{{definition_id}}/operations/{{operation_id}}")
async def panel_delete_rest_operation(definition_id: str, operation_id: str, request: Request,
                                      db: AsyncSession = Depends(get_db)):
    await require_admin_api(request, db)
    return JSONResponse(await definitions.delete_operation(db, definition_id, operation_id))


@router.post(f"{BASE}/{{definition_id}}/operations/{{operation_id}}/test")
async def panel_test_rest_operation(definition_id: str, operation_id: str, request: Request,
                                    payload: dict[str, Any] = Body(default_factory=dict),
                                    db: AsyncSession = Depends(get_db)):
    user = await require_admin_api(request, db)
    return JSONResponse(await definitions.admin_test_call(db, definition_id, operation_id, payload,
                                                          admin_user_id=user.id))


@router.get(f"{BASE}/{{definition_id}}/connections")
async def panel_list_rest_connections(definition_id: str, request: Request, db: AsyncSession = Depends(get_db)):
    await require_admin_api(request, db)
    return JSONResponse(await connections.list_connections(db, definition_id))


@router.post(f"{BASE}/{{definition_id}}/connections")
async def panel_create_rest_connection(definition_id: str, request: Request, payload: dict[str, Any] = Body(...),
                                       db: AsyncSession = Depends(get_db)):
    await require_admin_api(request, db)
    return JSONResponse(await connections.create_connection(db, definition_id, payload))


@router.put(f"{BASE}/{{definition_id}}/connections/{{connection_id}}")
async def panel_update_rest_connection(definition_id: str, connection_id: str, request: Request,
                                       payload: dict[str, Any] = Body(...), db: AsyncSession = Depends(get_db)):
    await require_admin_api(request, db)
    return JSONResponse(await connections.update_connection(db, definition_id, connection_id, payload))


@router.delete(f"{BASE}/{{definition_id}}/connections/{{connection_id}}")
async def panel_delete_rest_connection(definition_id: str, connection_id: str, request: Request,
                                       db: AsyncSession = Depends(get_db)):
    await require_admin_api(request, db)
    return JSONResponse(await connections.delete_connection(db, definition_id, connection_id))


@router.get("/chat/api/panel/rest-api-calls")
async def panel_recent_rest_calls(request: Request, limit: int = 50, definition_id: str | None = None,
                                  op_id: str | None = None, db: AsyncSession = Depends(get_db)):
    await require_admin_api(request, db)
    return JSONResponse(await definitions.recent_calls(db, limit=limit, definition_id=definition_id or None,
                                                       operation_id=op_id or None))
