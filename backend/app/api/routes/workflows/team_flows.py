"""Flows for teams: list, create from a template, read with history and this month's cost, change, run now, remove,
read a run's brief; plus the Workspace's rule of who may make flows and the places its flows may post to."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from ....db import get_db
from ....models import AuditLog, User
from ....services.auth import get_current_user
from ....services.flow_access.authoring import (
    ADMIN_ROLES,
    AUTHORS_ADMINS,
    AUTHORS_MEMBERS,
    SETTING_KEY,
    authors_setting,
    require_flow_admin,
    workspace_role,
)
from ....services.flows import post_targets, store
from ....services.flows.brief import read_brief, read_provenance

router = APIRouter(prefix="/api/v1/team-flows", tags=["team-flows"])


@router.get("")
async def get_flows(workspace_id: str, current_user: User = Depends(get_current_user),
                    db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    return {"flows": await store.list_flows(db, user=current_user, workspace_id=workspace_id)}


@router.post("", status_code=201)
async def post_flow(body: dict[str, Any] = Body(...), current_user: User = Depends(get_current_user),
                    db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    return {"flow": await store.create_flow(db, user=current_user, payload=body)}


@router.get("/sources")
async def get_flow_sources(workspace_id: str, current_user: User = Depends(get_current_user),
                           db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    from ....services.flows.sources import sources_view

    project, role = await workspace_role(db, current_user, workspace_id)
    return {"sources": await sources_view(db, project), "may_connect": role in ADMIN_ROLES}


@router.put("/sources")
async def put_flow_source(workspace_id: str, body: dict[str, Any] = Body(...),
                          current_user: User = Depends(get_current_user),
                          db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    from ....services.flows.sources import change_binding

    project = await require_flow_admin(db, current_user, workspace_id)
    sources = await change_binding(db, project, body)
    await db.commit()
    return {"sources": sources}


@router.post("/generate")
async def post_flow_generate(body: dict[str, Any] = Body(...), current_user: User = Depends(get_current_user),
                             db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    from ....services.flows.generation import generate_flow

    return await generate_flow(db, user=current_user, payload=body)


@router.get("/blocks")
async def get_flow_blocks(current_user: User = Depends(get_current_user)) -> dict[str, Any]:
    from ....services.flows.blocks import block_specs

    return {"kinds": [spec.view() for spec in block_specs()]}


@router.get("/settings")
async def get_flow_settings(workspace_id: str, current_user: User = Depends(get_current_user),
                            db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    from ....services.config_store.seat_generation import seat_generation_allowed
    from ....services.flows.trigger_watch import poll_minutes

    project, role = await workspace_role(db, current_user, workspace_id)
    return {"authors": authors_setting(project), "may_author": role in {"owner", "admin"} or (
        authors_setting(project) == AUTHORS_MEMBERS and role == "member"),
        "seat_generation_allowed": await seat_generation_allowed(db), "poll_minutes": poll_minutes(project)}


@router.put("/settings")
async def put_flow_settings(workspace_id: str, body: dict[str, Any] = Body(...),
                            current_user: User = Depends(get_current_user),
                            db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    from ....services.flows.trigger_watch import checked_poll_minutes

    project = await require_flow_admin(db, current_user, workspace_id)
    changes: dict[str, Any] = {}
    if "authors" in body or "poll_minutes" not in body:
        if body.get("authors") not in (AUTHORS_MEMBERS, AUTHORS_ADMINS):
            raise HTTPException(status_code=422, detail={"code": "flow_authors_invalid",
                                                         "message": "Flows are made by 'members' or 'admins'."})
        changes["authors"] = body["authors"]
    if "poll_minutes" in body:
        changes["poll_minutes"] = checked_poll_minutes(body["poll_minutes"])
    project.config = {**dict(project.config or {}), SETTING_KEY: {**dict(dict(project.config or {}).get(
        SETTING_KEY) or {}), **changes}}
    db.add(AuditLog(user_id=current_user.id, action="flow_settings.changed", resource_type="project",
                    resource_id=project.id, project_id=project.id, details=changes))
    await db.commit()
    return changes


@router.get("/post-targets")
async def get_post_targets(workspace_id: str, current_user: User = Depends(get_current_user),
                           db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    return {"targets": await post_targets.list_post_targets(db, user=current_user, workspace_id=workspace_id)}


@router.patch("/post-targets/{post_target_id}")
async def patch_post_target(post_target_id: str, body: dict[str, Any] = Body(...),
                            current_user: User = Depends(get_current_user),
                            db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    return {"target": await post_targets.set_post_target_ceiling(
        db, user=current_user, target_id=post_target_id, ceiling=body.get("classification_ceiling"))}


@router.delete("/post-targets/{post_target_id}")
async def delete_post_target(post_target_id: str, current_user: User = Depends(get_current_user),
                             db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    await post_targets.remove_post_target(db, user=current_user, target_id=post_target_id)
    return {"removed": True}


@router.get("/when-types")
async def get_when_types(workspace_id: str, current_user: User = Depends(get_current_user),
                         db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    from ....services.flows.trigger_when import when_types

    return {"types": await when_types(db, user=current_user, workspace_id=workspace_id)}


@router.get("/{flow_id}")
async def get_flow(flow_id: str, current_user: User = Depends(get_current_user),
                   db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    return {"flow": await store.read_flow(db, user=current_user, flow_id=flow_id)}


@router.patch("/{flow_id}")
async def patch_flow(flow_id: str, body: dict[str, Any] = Body(...), current_user: User = Depends(get_current_user),
                     db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    return {"flow": await store.update_flow(db, user=current_user, flow_id=flow_id, payload=body)}


@router.delete("/{flow_id}")
async def delete_flow(flow_id: str, current_user: User = Depends(get_current_user),
                      db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    await store.remove_flow(db, user=current_user, flow_id=flow_id)
    return {"removed": True}


@router.get("/{flow_id}/editor")
async def get_flow_editor(flow_id: str, current_user: User = Depends(get_current_user),
                          db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    from ....services.flows.editor import editor_view

    return await editor_view(db, user=current_user, flow_id=flow_id)


@router.put("/{flow_id}/draft")
async def put_flow_draft(flow_id: str, body: dict[str, Any] = Body(...), current_user: User = Depends(get_current_user),
                         db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    from ....services.flows.editor import save_draft

    return await save_draft(db, user=current_user, flow_id=flow_id, blocks=body.get("blocks"))


@router.post("/{flow_id}/publish")
async def post_flow_publish(flow_id: str, current_user: User = Depends(get_current_user),
                            db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    from ....services.flows.editor import publish_draft

    return await publish_draft(db, user=current_user, flow_id=flow_id)


@router.put("/{flow_id}/when")
async def put_flow_when(flow_id: str, body: dict[str, Any] = Body(...), current_user: User = Depends(get_current_user),
                        db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    from ....services.flows.trigger_when import set_when

    return {"flow": await set_when(db, user=current_user, flow_id=flow_id, payload=body)}


@router.post("/{flow_id}/run")
async def run_flow_now(flow_id: str, current_user: User = Depends(get_current_user),
                       db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    return await store.run_flow(db, user=current_user, flow_id=flow_id)


@router.get("/{flow_id}/runs/{run_id}/brief")
async def get_run_brief(flow_id: str, run_id: str, current_user: User = Depends(get_current_user),
                        db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    return await read_brief(db, user=current_user, flow_id=flow_id, run_id=run_id)


@router.get("/{flow_id}/runs/{run_id}/provenance")
async def get_run_provenance(flow_id: str, run_id: str, current_user: User = Depends(get_current_user),
                             db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    return await read_provenance(db, user=current_user, flow_id=flow_id, run_id=run_id)
