"""Knowledge › Sources settings of a Workspace: the source ACL switch, and what installed source providers add."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, field_validator
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.authorization.authority import is_global_admin

from ....db import get_db
from ....models import User
from ....services.auth import get_current_user
from ....services.knowledge.access.authorization import (
    WORKSPACE_WRITE_FORBIDDEN_DETAIL,
    AuthorizedWorkspace,
    WorkspaceWriteForbiddenError,
    authorize_workspace,
)
from ....services.knowledge.ledger.errors import EvidenceLedgerError
from ....services.knowledge.sources.sync.acl_switch import enforcement_state, set_enforcement
from ._knowledge_evidence_http import evidence_http_error
from ._knowledge_provider_routes import include_workspace_routes

router = APIRouter(prefix="/api/v1/workspaces/{workspace_id}/knowledge", tags=["workspace-knowledge"])

ACL_SWITCH_ADMIN_ONLY = {"code": "source_acl_enforce_admin_only",
                         "message": "Only a platform admin can change whether this Workspace enforces source ACLs."}


class EnforceBody(BaseModel):
    enforce: bool
    reason: str
    dry_run: bool = False

    @field_validator("reason")
    @classmethod
    def _reason_given(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("A reason is required.")
        return value.strip()


async def _workspace(db: AsyncSession, user: User, workspace_id: str, *, author: bool) -> AuthorizedWorkspace:
    try:
        return await authorize_workspace(db, current_user=user, workspace_id=workspace_id, require_author=author)
    except WorkspaceWriteForbiddenError:
        raise HTTPException(status_code=403, detail=WORKSPACE_WRITE_FORBIDDEN_DETAIL) from None
    except EvidenceLedgerError as error:
        raise evidence_http_error(error) from None


async def _platform_admin_workspace(db: AsyncSession, user: User, workspace_id: str) -> AuthorizedWorkspace:
    authorized = await _workspace(db, user, workspace_id, author=False)
    if not await is_global_admin(db, user.id):
        raise HTTPException(status_code=403, detail=ACL_SWITCH_ADMIN_ONLY)
    return authorized


@router.get("/source-acl")
async def get_source_acl(
    workspace_id: str, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> dict:
    authorized = await _platform_admin_workspace(db, current_user, workspace_id)
    return await enforcement_state(db, authorized.project_id)


@router.put("/source-acl")
async def put_source_acl(
    workspace_id: str,
    body: EnforceBody,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    authorized = await _platform_admin_workspace(db, current_user, workspace_id)
    return await set_enforcement(db, project_id=authorized.project_id, enforce=body.enforce, reason=body.reason,
                                 actor_id=current_user.id, dry_run=body.dry_run)


include_workspace_routes(router)
