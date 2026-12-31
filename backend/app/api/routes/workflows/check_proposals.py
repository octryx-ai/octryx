"""Proposed conventions and checks of a Workspace (From Correction to Check)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_db
from app.models import AuditLog, User
from app.services.auth import get_current_user
from app.services.check_proposal_store import store
from app.services.check_proposal_store.rules import CheckProposalRefusedError, approver_missing, reason_refusal
from app.services.knowledge.access.authorization import authorize_workspace
from app.services.knowledge.ledger.errors import EvidenceLedgerError

from ..knowledge._knowledge_evidence_http import evidence_http_error

proposals_router = APIRouter(prefix="/api/v1/workspaces/{workspace_id}/check-proposals", tags=["check-proposals"])


class EditRequest(BaseModel):
    draft: dict[str, Any] | None = None
    message: dict[str, str] | None = None
    severity: str | None = Field(default=None, max_length=10)


class ApproveRequest(BaseModel):
    accept_unproven: bool = False
    note: str = Field(default="", max_length=500)


class ReasonRequest(BaseModel):
    reason: str = Field(default="", max_length=500)


class SettingsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    threshold: int | None = None
    approver_permission: str | None = None
    sources: list[str] | None = None


class EnabledRequest(BaseModel):
    enabled: bool
    reason: str = Field(default="", max_length=500)


async def _member(db: AsyncSession, user: User, workspace_id: str) -> None:
    try:
        await authorize_workspace(db, current_user=user, workspace_id=workspace_id)
    except EvidenceLedgerError as error:
        raise evidence_http_error(error) from None


async def _may_approve(db: AsyncSession, user: User, workspace_id: str) -> bool:
    from app.services.check_proposals.approver import may_approve

    return await may_approve(db, user, workspace_id)


def _http(error: CheckProposalRefusedError) -> HTTPException:
    return HTTPException(error.status, {"code": error.code, "message": error.message})


async def _audit(db: AsyncSession, user: User, workspace_id: str, row: dict[str, Any], action: str,
                 **said: Any) -> dict[str, Any]:
    details = {"workspace_id": workspace_id, "state": row["state"],
               **{key: value for key, value in said.items() if value not in (None, "")}}
    db.add(AuditLog(user_id=user.id, action=f"check_proposal.{action}", resource_type="check_proposal",
                    resource_id=row["id"], project_id=workspace_id, details=details))
    await db.commit()
    return row


@proposals_router.get("")
async def list_proposals(workspace_id: str, state: str = "", user: User = Depends(get_current_user),
                         db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    await _member(db, user, workspace_id)
    states = {part.strip() for part in state.split(",") if part.strip()} or None
    found = await store.list_proposals(db, workspace_id, states)
    return {**found, "may_approve": await _may_approve(db, user, workspace_id)}


@proposals_router.get("/settings")
async def get_settings(workspace_id: str, user: User = Depends(get_current_user),
                       db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    await _member(db, user, workspace_id)
    return await store.workspace_settings(db, workspace_id)


# A Workspace admin sets who approves; every change is audited with its before and after values.
@proposals_router.put("/settings")
async def put_settings(workspace_id: str, body: SettingsRequest, user: User = Depends(get_current_user),
                       db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    from app.services.knowledge.access.authorization import WorkspaceWriteForbiddenError

    try:
        await authorize_workspace(db, current_user=user, workspace_id=workspace_id, require_author=True)
    except EvidenceLedgerError as error:
        raise evidence_http_error(error) from None
    except WorkspaceWriteForbiddenError:
        raise HTTPException(403, {"code": "workspace_admin_required", "message": "Only a Workspace owner or admin "
                                  "changes the check-proposal settings; instead ask one of them."}) from None
    changes = body.model_dump(exclude_none=True)
    # Otherwise any Workspace admin could widen an owner-only setting to themselves.
    if "approver_permission" in changes and not await _may_approve(db, user, workspace_id):
        raise _http(approver_missing("change who approves"))
    try:
        result = await store.change_settings(db, workspace_id, changes)
    except CheckProposalRefusedError as error:
        raise _http(error) from None
    if result["changed"]:
        db.add(AuditLog(user_id=user.id, action="check_proposal.settings_changed",
                        resource_type="check_proposal_settings", resource_id=workspace_id, project_id=workspace_id,
                        details={"workspace_id": workspace_id, "changed": result["changed"]}))
    await db.commit()
    return result["settings"]


@proposals_router.get("/{proposal_id}")
async def get_proposal(workspace_id: str, proposal_id: str, user: User = Depends(get_current_user),
                       db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    await _member(db, user, workspace_id)
    try:
        return await store.get(db, workspace_id, proposal_id)
    except CheckProposalRefusedError as error:
        raise _http(error) from None


@proposals_router.post("/{proposal_id}/edit")
async def edit_proposal(workspace_id: str, proposal_id: str, body: EditRequest,
                        user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    await _member(db, user, workspace_id)
    if not await _may_approve(db, user, workspace_id):
        raise _http(approver_missing("change checks"))
    try:
        changes = body.model_dump(exclude_none=True)
        row = await store.edit(db, workspace_id, proposal_id, user_id=user.id, body=changes)
    except CheckProposalRefusedError as error:
        raise _http(error) from None
    return await _audit(db, user, workspace_id, row, "edited")


@proposals_router.post("/{proposal_id}/approve")
async def approve_proposal(workspace_id: str, proposal_id: str, body: ApproveRequest,
                           user: User = Depends(get_current_user),
                           db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    await _member(db, user, workspace_id)
    if body.accept_unproven and (missing := reason_refusal(body.note)):
        # A check without proof is the risky case: whoever approves it says why.
        raise _http(CheckProposalRefusedError(missing.code, "Say why you approve this check without proof, in 1 to "
                                              "500 characters.", 422))
    try:
        decide = {"user_id": user.id, "may_approve": await _may_approve(db, user, workspace_id),
                  "accept_unproven": body.accept_unproven, "note": body.note}
        row = await store.approve(db, workspace_id, proposal_id, **decide)
    except CheckProposalRefusedError as error:
        raise _http(error) from None
    return await _audit(db, user, workspace_id, row, "approved", accept_unproven=body.accept_unproven or None,
                        note=body.note.strip())


@proposals_router.post("/{proposal_id}/draft-check")
async def draft_check(workspace_id: str, proposal_id: str, user: User = Depends(get_current_user),
                      db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    await _member(db, user, workspace_id)
    try:
        row = await store.request_check(db, workspace_id, proposal_id,
                                        may_approve=await _may_approve(db, user, workspace_id))
    except CheckProposalRefusedError as error:
        raise _http(error) from None
    return await _audit(db, user, workspace_id, row, "check_requested")


@proposals_router.post("/{proposal_id}/back-to-convention")
async def back_to_convention(workspace_id: str, proposal_id: str, user: User = Depends(get_current_user),
                             db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    await _member(db, user, workspace_id)
    try:
        row = await store.back_to_convention(db, workspace_id, proposal_id,
                                             may_approve=await _may_approve(db, user, workspace_id))
    except CheckProposalRefusedError as error:
        raise _http(error) from None
    return await _audit(db, user, workspace_id, row, "back_to_convention")


@proposals_router.post("/from-session/{session_id}")
async def propose_from_session(workspace_id: str, session_id: str, user: User = Depends(get_current_user),
                               db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    from app.services.check_proposals.session_lessons import propose_from_session as propose

    await _member(db, user, workspace_id)
    if not await _may_approve(db, user, workspace_id):
        raise _http(approver_missing("propose lessons from a session"))
    try:
        return await propose(db, workspace_id=workspace_id, session_id=session_id, user_id=str(user.id))
    except CheckProposalRefusedError as error:
        raise _http(error) from None


@proposals_router.post("/{proposal_id}/reject")
async def reject_proposal(workspace_id: str, proposal_id: str, body: ReasonRequest,
                          user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    await _member(db, user, workspace_id)
    try:
        decide = {"user_id": user.id, "may_approve": await _may_approve(db, user, workspace_id), "reason": body.reason}
        row = await store.reject(db, workspace_id, proposal_id, **decide)
    except CheckProposalRefusedError as error:
        raise _http(error) from None
    return await _audit(db, user, workspace_id, row, "rejected", reason=body.reason.strip())


@proposals_router.post("/{proposal_id}/enabled")
async def switch_proposal(workspace_id: str, proposal_id: str, body: EnabledRequest,
                          user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    await _member(db, user, workspace_id)
    try:
        decide = {"may_approve": await _may_approve(db, user, workspace_id), "value": body.enabled,
                  "reason": body.reason}
        row = await store.set_enabled(db, workspace_id, proposal_id, user_id=user.id, **decide)
    except CheckProposalRefusedError as error:
        raise _http(error) from None
    return await _audit(db, user, workspace_id, row, "switched", enabled=body.enabled, reason=body.reason.strip())


def _mounted() -> APIRouter:
    from . import agent_checks

    mounted = APIRouter()
    for part in (proposals_router, agent_checks.router, agent_checks.team_router):
        mounted.include_router(part)
    return mounted


router = _mounted()
