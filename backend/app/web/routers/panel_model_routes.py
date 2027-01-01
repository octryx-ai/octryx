"""Admin › Models: the bundled LiteLLM's model routes (``services/model_gateway/bundled_routes``) and its health; the
chat learns only whether it answers."""

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_db
from app.services.audit_trail.config_changes import record_admin_config_audit
from app.services.data_classification.instance_default import instance_default_for
from app.services.model_gateway.health import STATE_UNKNOWN, bundled_snapshot
from app.services.model_selection.platform_order import clear_platform_default
from app.services.provider_setup import bundled_routes
from app.web.route_security import require_active_api_principal, require_admin_api

router = APIRouter()


def _audit(db: AsyncSession, user, action: str, alias: str, after: dict | None) -> None:
    # The route without its credential: the audit row never holds a key.
    record_admin_config_audit(db, actor_user_id=user.id, action=action, resource_type="model_route",
                              resource_id=alias, project_id=None, before=None, after=after,
                              details={"operation": action.rsplit(".", 1)[-1]})


@router.get("/chat/api/panel/model-routes")
async def panel_list_model_routes(request: Request, db: AsyncSession = Depends(get_db)):
    await require_admin_api(request, db)
    return JSONResponse(await bundled_routes.list_routes(db))


@router.get("/chat/api/panel/model-gateway/health")
async def panel_model_gateway_health(request: Request, db: AsyncSession = Depends(get_db)):
    # Its own route: the health shows when LiteLLM is down and the route list cannot load.
    await require_admin_api(request, db)
    return JSONResponse({"health": bundled_snapshot()})


@router.get("/chat/api/model-gateway/state")
async def chat_model_gateway_state(request: Request, db: AsyncSession = Depends(get_db)):
    # For the composer's notice: the last error and its details stay in Admin › Models.
    await require_active_api_principal(request, db)
    seen = bundled_snapshot()
    return JSONResponse({"state": seen["state"] if seen else STATE_UNKNOWN})


@router.post("/chat/api/panel/model-routes")
async def panel_create_model_route(request: Request, db: AsyncSession = Depends(get_db)):
    user = await require_admin_api(request, db)
    route = await bundled_routes.save_route(db, dict(await request.json()))
    _audit(db, user, "admin.model_route.created", route["alias"], route)
    instance_default, _state, _source = await instance_default_for(db)
    await clear_platform_default(db, instance_default=instance_default, actor_id=user.id)
    await db.commit()
    return JSONResponse(route)


@router.put("/chat/api/panel/model-routes/{alias}")
async def panel_update_model_route(alias: str, request: Request, db: AsyncSession = Depends(get_db)):
    user = await require_admin_api(request, db)
    route = await bundled_routes.save_route(db, dict(await request.json()), alias=alias)
    _audit(db, user, "admin.model_route.updated", alias, route)
    await db.commit()
    return JSONResponse(route)


@router.delete("/chat/api/panel/model-routes/{alias}")
async def panel_delete_model_route(alias: str, request: Request, db: AsyncSession = Depends(get_db)):
    user = await require_admin_api(request, db)
    await bundled_routes.delete_route(db, alias)
    _audit(db, user, "admin.model_route.deleted", alias, None)
    await db.commit()
    return JSONResponse({"deleted": alias})


@router.post("/chat/api/panel/model-routes/{alias}/test")
async def panel_test_model_route(alias: str, request: Request, db: AsyncSession = Depends(get_db)):
    await require_admin_api(request, db)
    return JSONResponse(await bundled_routes.test_route(db, alias))
