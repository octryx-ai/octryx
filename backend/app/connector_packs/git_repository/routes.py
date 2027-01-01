"""Routes of repository sources, mounted under the Workspace's Knowledge connectors while this provider is installed."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, SecretStr
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes.knowledge.provider_http import (
    authorize_source,
    evidence_http_error,
    require_connector,
    secret_value,
    source_refusal,
)
from app.db import get_db
from app.models import User
from app.services.auth import get_current_user
from app.services.knowledge.ledger.errors import EvidenceLedgerError
from app.services.knowledge.sources.sync.contract import ConnectorError
from app.services.knowledge.sources.sync.git_autolink import (
    describe_candidates,
    git_connection_candidates,
    unlinked_scope,
)
from app.services.knowledge.sources.sync.git_token_service import clear_git_token, replace_git_token
from app.services.knowledge.sources.sync.service import set_access_mode
from app.services.knowledge.sources.sync.service_describe import describe_connector

router = APIRouter()


class AccessModeBody(BaseModel):
    access_mode: Literal["read_only", "read_write"]


class GitTokenBody(BaseModel):
    git_token: SecretStr


@router.get("/_git-connection-candidates")
async def git_connection_candidates_for_repository(
    workspace_id: str,
    repository_url: str = Query(..., max_length=300),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """The connections a repository form offers for ``repository_url`` (authors): usable here for Knowledge, with a
    credential, on the repository's host and with it inside their ``knowledge`` scope (``git_autolink.py``)."""
    authorized = await authorize_source(db, current_user, workspace_id, author=True)
    try:
        scope = unlinked_scope(repository_url)
    except EvidenceLedgerError as error:
        raise evidence_http_error(error) from None
    candidates = await git_connection_candidates(db, authorized.project_id, scope)
    return {"repository_url": scope["remote"], "candidates": describe_candidates(candidates)}


@router.put("/{connector_key}/access-mode")
async def set_workspace_connector_access_mode(
    workspace_id: str,
    connector_key: str,
    body: AccessModeBody,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """``read_only`` | ``read_write`` of a repository source linked to a connection (authors; audited)."""
    authorized = await authorize_source(db, current_user, workspace_id, author=True)
    row = await require_connector(db, authorized, connector_key)
    try:
        row = await set_access_mode(db, authorized=authorized, row=row, access_mode=body.access_mode,
                                    actor_id=current_user.id)
    except (ConnectorError, EvidenceLedgerError) as error:
        raise _refused(error) from None
    return await describe_connector(db, row)


@router.put("/{connector_key}/git-token")
async def replace_workspace_connector_git_token(
    workspace_id: str,
    connector_key: str,
    body: GitTokenBody,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Set or replace a Data Center repository source's own Git token (authors; checked first; audited)."""
    authorized = await authorize_source(db, current_user, workspace_id, author=True)
    row = await require_connector(db, authorized, connector_key)
    try:
        row = await replace_git_token(db, authorized=authorized, row=row, git_token=secret_value(body.git_token),
                                      actor_id=current_user.id)
    except (ConnectorError, EvidenceLedgerError) as error:
        raise _refused(error) from None
    return await describe_connector(db, row)


@router.delete("/{connector_key}/git-token")
async def remove_workspace_connector_git_token(
    workspace_id: str,
    connector_key: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Remove the source's own Git token; Git signs in with the connection again (authors; audited)."""
    authorized = await authorize_source(db, current_user, workspace_id, author=True)
    row = await require_connector(db, authorized, connector_key)
    try:
        row = await clear_git_token(db, authorized=authorized, row=row, actor_id=current_user.id)
    except (ConnectorError, EvidenceLedgerError) as error:
        raise _refused(error) from None
    return await describe_connector(db, row)


def _refused(error: ConnectorError | EvidenceLedgerError) -> HTTPException:
    return source_refusal(error.reason) if isinstance(error, ConnectorError) else evidence_http_error(error)
