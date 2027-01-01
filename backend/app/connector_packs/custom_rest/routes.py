"""Routes of Custom REST sources, mounted under the Workspace's Knowledge while this provider is installed."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes.knowledge.provider_http import (
    ConnectorConfigBody,
    authorize_source,
    evidence_http_error,
    invalid_source_field,
    source_refusal,
    submitted_config,
)
from app.db import get_db
from app.models import User
from app.services.auth import get_current_user
from app.services.authorization.authority import is_global_admin
from app.services.knowledge.ledger.errors import EvidenceLedgerError
from app.services.knowledge.sources.sync.config import validate_config
from app.services.knowledge.sources.sync.contract import ConnectorError
from app.services.knowledge.sources.sync.owner_rules import SourceRuleRefusedError
from app.services.knowledge.sources.sync.rest_discovery import rest_source_catalog
from app.services.knowledge.sources.sync.rest_preview import sample_rest_source
from app.services.knowledge.sources.sync.scope_errors import InvalidRestSourceError

connector_router = APIRouter()
workspace_router = APIRouter()


@connector_router.post("/{connector_key}/sample")
async def sample_workspace_connector(
    workspace_id: str,
    connector_key: str,
    body: ConnectorConfigBody,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Dry run of a ``custom_rest`` draft (authors): one page mapped to items, nothing ingested or saved."""
    authorized = await authorize_source(db, current_user, workspace_id, author=True)
    if body.kind != "custom_rest":
        raise source_refusal("sample_not_supported")
    try:
        config = validate_config(connector_key=connector_key, **submitted_config(body))
        return await sample_rest_source(db, authorized=authorized, config=config, actor_id=current_user.id)
    except SourceRuleRefusedError as error:
        raise HTTPException(status_code=403, detail=error.detail()) from None
    except ConnectorError as error:
        raise source_refusal(error.reason) from None
    except InvalidRestSourceError as error:
        raise invalid_source_field(error) from None
    except EvidenceLedgerError as error:
        raise evidence_http_error(error) from None


@workspace_router.get("/rest-sources")
async def get_rest_source_catalog(
    workspace_id: str, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> dict:
    """What a ``custom_rest`` source of this Workspace can read (Workspace owner/admin, or a platform admin)."""
    authorized = await authorize_source(db, current_user, workspace_id, author=True)
    return await rest_source_catalog(db, authorized.project_id,
                                     platform_admin=await is_global_admin(db, current_user.id))
