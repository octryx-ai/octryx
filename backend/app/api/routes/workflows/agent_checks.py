"""Agent checks of a Workspace or of a team: rules in words the PR review bot runs as status checks."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_db
from app.models import AuditLog, Project, Team, TeamMember, TeamProject, User
from app.services.auth import get_current_user
from app.services.check_proposals.agent_checks import store
from app.services.check_proposals.rules import CheckProposalRefusedError

router = APIRouter(prefix="/api/v1/workspaces/{workspace_id}/agent-checks", tags=["agent-checks"])
team_router = APIRouter(prefix="/api/v1/teams/{team_id}/agent-checks", tags=["agent-checks"])
TEAM_DECIDERS = frozenset({"owner", "admin"})


class CheckRequest(BaseModel):
    name: str | None = Field(default=None, max_length=200)
    rule: str | None = Field(default=None, max_length=2000)
    scope: dict[str, Any] | None = None
    severity: str | None = Field(default=None, max_length=20)


class NoteRequest(BaseModel):
    note: str = Field(default="", max_length=500)


class ReasonRequest(BaseModel):
    reason: str = Field(default="", max_length=500)


class EnabledRequest(BaseModel):
    enabled: bool
    reason: str = Field(default="", max_length=500)


def _http(error: CheckProposalRefusedError) -> HTTPException:
    return HTTPException(error.status, {"code": error.code, "message": error.message})


@dataclass(frozen=True)
class Place:
    owner: store.Owner
    may_approve: bool
    user: User
    project_id: str | None
    resource_type: str


async def workspace_place(workspace_id: str, user: User = Depends(get_current_user),
                          db: AsyncSession = Depends(get_db)) -> Place:
    from .check_proposals import _may_approve, _member

    await _member(db, user, workspace_id)
    return Place(store.workspace(workspace_id), await _may_approve(db, user, workspace_id), user, workspace_id,
                 "agent_check")


async def team_place(team_id: str, user: User = Depends(get_current_user),
                     db: AsyncSession = Depends(get_db)) -> Place:
    from app.services.admin.governance.admin_access_service import is_global_admin

    member = await db.get(TeamMember, {"team_id": team_id, "user_id": user.id})
    admin = await is_global_admin(db, str(user.id))
    if await db.get(Team, team_id) is None or (member is None and not admin):
        raise HTTPException(404, {"code": "not_found", "message": "No such team of yours."})
    return Place(store.team(team_id), admin or (member is not None and member.role in TEAM_DECIDERS), user, None,
                 "team_agent_check")


async def _teams(db: AsyncSession, user: User, workspace_id: str) -> list[dict[str, str]]:
    # The teams linked to this Workspace whose checks run here and that the viewer belongs to.
    rows = (await db.execute(select(Team.id, Team.name).join(TeamProject, TeamProject.team_id == Team.id).join(
        TeamMember, TeamMember.team_id == Team.id).where(TeamProject.project_id == workspace_id,
                                                        TeamMember.user_id == user.id).order_by(Team.name))).all()
    return [{"id": ident, "name": name} for ident, name in rows]


async def _decided(db: AsyncSession, place: Place, call: Any, action: str, **said: Any) -> dict[str, Any]:
    try:
        row = await call()
    except CheckProposalRefusedError as error:
        raise _http(error) from None
    owner = {place.owner.column: place.owner.id}
    details = {**owner, "key": row["key"], "version": row["version"], "state": row["state"],
               **{key: value for key, value in said.items() if value not in (None, "")}}
    db.add(AuditLog(user_id=place.user.id, action=f"agent_check.{action}", resource_type=place.resource_type,
                    resource_id=row["id"], project_id=place.project_id, details=details))
    await db.commit()
    return row


async def _listed(db: AsyncSession, place: Place) -> dict[str, Any]:
    return {**await store.list_checks(db, place.owner), "may_approve": place.may_approve}


async def _versions(db: AsyncSession, place: Place, check_id: str) -> dict[str, Any]:
    try:
        return {"items": await store.history(db, place.owner, check_id)}
    except CheckProposalRefusedError as error:
        raise _http(error) from None


def _calls(db: AsyncSession, place: Place, check_id: str = "") -> dict[str, Any]:
    who = {"user_id": place.user.id, "may_approve": place.may_approve}
    return {
        "create": lambda values: store.create(db, place.owner, values, **who),
        "change": lambda values: store.change(db, place.owner, check_id, values, **who),
        "approve": lambda note: store.approve(db, place.owner, check_id, note=note, **who),
        "reject": lambda reason: store.reject(db, place.owner, check_id, reason=reason, **who),
        "enabled": lambda value, reason: store.set_enabled(db, place.owner, check_id, value=value, reason=reason,
                                                            **who),
    }


@router.get("")
async def list_checks(workspace_id: str, place: Place = Depends(workspace_place),
                      db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    off = store.switched_off_here(await db.get(Project, workspace_id))
    return {**await _listed(db, place), "teams": await _teams(db, place.user, workspace_id), "team_off": sorted(off)}


@router.get("/{check_id}/versions")
async def versions(workspace_id: str, check_id: str, place: Place = Depends(workspace_place),
                   db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    return await _versions(db, place, check_id)


@router.post("")
async def create(workspace_id: str, body: CheckRequest, place: Place = Depends(workspace_place),
                 db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    values = body.model_dump(exclude_none=True)
    return await _decided(db, place, lambda: _calls(db, place)["create"](values), "created")


@router.post("/{check_id}/change")
async def change(workspace_id: str, check_id: str, body: CheckRequest, place: Place = Depends(workspace_place),
                 db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    values = body.model_dump(exclude_none=True)
    return await _decided(db, place, lambda: _calls(db, place, check_id)["change"](values), "changed",
                          fields=sorted(values))


@router.post("/{check_id}/approve")
async def approve(workspace_id: str, check_id: str, body: NoteRequest, place: Place = Depends(workspace_place),
                  db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    return await _decided(db, place, lambda: _calls(db, place, check_id)["approve"](body.note), "approved",
                          note=body.note)


@router.post("/{check_id}/reject")
async def reject(workspace_id: str, check_id: str, body: ReasonRequest, place: Place = Depends(workspace_place),
                 db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    return await _decided(db, place, lambda: _calls(db, place, check_id)["reject"](body.reason), "rejected",
                          reason=body.reason)


@router.post("/{check_id}/enabled")
async def set_enabled(workspace_id: str, check_id: str, body: EnabledRequest, place: Place = Depends(workspace_place),
                      db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    return await _decided(db, place, lambda: _calls(db, place, check_id)["enabled"](body.enabled, body.reason),
                          "switched", enabled=body.enabled, reason=body.reason)


@router.post("/team/{team_check_id}/here")
async def set_team_check_here(workspace_id: str, team_check_id: str, body: EnabledRequest,
                              place: Place = Depends(workspace_place),
                              db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    here = Place(place.owner, place.may_approve, place.user, workspace_id, "team_agent_check")
    return await _decided(db, here, lambda: store.set_team_check_here(
        db, workspace_id, team_check_id, user_id=place.user.id, may_approve=place.may_approve, value=body.enabled,
        reason=body.reason), "switched_here", enabled=body.enabled, reason=body.reason)


@team_router.get("")
async def list_team_checks(team_id: str, place: Place = Depends(team_place),
                           db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    return await _listed(db, place)


@team_router.get("/{team_check_id}/versions")
async def team_versions(team_id: str, team_check_id: str, place: Place = Depends(team_place),
                        db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    return await _versions(db, place, team_check_id)


@team_router.post("")
async def create_team_check(team_id: str, body: CheckRequest, place: Place = Depends(team_place),
                            db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    values = body.model_dump(exclude_none=True)
    return await _decided(db, place, lambda: _calls(db, place)["create"](values), "created")


@team_router.post("/{team_check_id}/change")
async def change_team_check(team_id: str, team_check_id: str, body: CheckRequest, place: Place = Depends(team_place),
                            db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    values = body.model_dump(exclude_none=True)
    return await _decided(db, place, lambda: _calls(db, place, team_check_id)["change"](values), "changed",
                          fields=sorted(values))


@team_router.post("/{team_check_id}/approve")
async def approve_team_check(team_id: str, team_check_id: str, body: NoteRequest, place: Place = Depends(team_place),
                             db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    return await _decided(db, place, lambda: _calls(db, place, team_check_id)["approve"](body.note), "approved",
                          note=body.note)


@team_router.post("/{team_check_id}/reject")
async def reject_team_check(team_id: str, team_check_id: str, body: ReasonRequest, place: Place = Depends(team_place),
                            db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    return await _decided(db, place, lambda: _calls(db, place, team_check_id)["reject"](body.reason), "rejected",
                          reason=body.reason)


@team_router.post("/{team_check_id}/enabled")
async def set_team_check_enabled(team_id: str, team_check_id: str, body: EnabledRequest,
                                 place: Place = Depends(team_place),
                                 db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    return await _decided(db, place, lambda: _calls(db, place, team_check_id)["enabled"](body.enabled, body.reason),
                          "switched", enabled=body.enabled, reason=body.reason)
