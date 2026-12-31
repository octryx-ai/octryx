"""Source Sync connectors of a Workspace: list, configure, delete, run once now, last run."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.knowledge.sources.sync.scope_errors import (
    InvalidPageTreeError,
    InvalidReleaseConfigError,
    InvalidRestSourceError,
)
from app.services.knowledge.sources.sync.service_describe import (
    describe_connector,
    describe_run,
    last_run,
    list_connectors,
)
from app.services.knowledge.sources.sync.service_run import run_connector

from ....db import get_db
from ....models import User
from ....services.auth import get_current_user
from ....services.knowledge.ledger.errors import EvidenceLedgerError
from ....services.knowledge.projection.workspace_knowledge_state import ensure_knowledge_enabled, knowledge_state
from ....services.knowledge.runtime import get_evidence_runtime
from ....services.knowledge.sources.sync.config import validate_config
from ....services.knowledge.sources.sync.contract import ConnectorError
from ....services.knowledge.sources.sync.git_autolink import ConnectionChoiceRequiredError
from ....services.knowledge.sources.sync.owner_rules import SourceRuleRefusedError
from ....services.knowledge.sources.sync.removal import delete_connector
from ....services.knowledge.sources.sync.runner import SyncRefusedError
from ....services.knowledge.sources.sync.scheduler import instance_scheduler_enabled
from ....services.knowledge.sources.sync.service import configure_connector
from ._knowledge_connector_http import (
    ConnectorConfigBody,
    _choice_required,
    authorize_source,
    invalid_source_field,
    release_config_refusal,
    require_connector,
    secret_value,
    source_refusal,
    submitted_config,
)
from ._knowledge_evidence_http import evidence_http_error
from ._knowledge_provider_routes import include_connector_routes

router = APIRouter(prefix="/api/v1/workspaces/{workspace_id}/knowledge/connectors", tags=["workspace-knowledge"])


@router.get("")
async def list_workspace_connectors(
    workspace_id: str, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> dict:
    authorized = await authorize_source(db, current_user, workspace_id, author=False)
    return {
        "connectors": await list_connectors(db, authorized),
        "may_author": authorized.may_author,
        # Read-only: whether this instance runs scheduled syncs at all.
        "instance_scheduler_enabled": instance_scheduler_enabled(),
        # Whether Knowledge is enabled for this Workspace (last recorded enablement).
        "knowledge": await knowledge_state(db, authorized.project_id),
    }


@router.put("/{connector_key}")
async def configure_workspace_connector(
    workspace_id: str,
    connector_key: str,
    body: ConnectorConfigBody,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    authorized = await authorize_source(db, current_user, workspace_id, author=True)
    try:
        config = validate_config(connector_key=connector_key, **submitted_config(body))
        # Only a repository provider declares ``git_token``; without it a submitted token was refused above.
        row = await configure_connector(db, authorized=authorized, config=config, actor_id=current_user.id,
                                        git_token=secret_value(getattr(body, "git_token", None)))
    except SourceRuleRefusedError as error:
        raise HTTPException(status_code=403, detail=error.detail()) from None
    except ConnectionChoiceRequiredError as error:
        raise _choice_required(error) from None
    except ConnectorError as error:
        raise source_refusal(error.reason) from None
    except InvalidReleaseConfigError as error:
        raise release_config_refusal(error) from None
    except (InvalidPageTreeError, InvalidRestSourceError) as error:
        raise invalid_source_field(error) from None
    except EvidenceLedgerError as error:
        raise evidence_http_error(error) from None
    # A configured connector needs Knowledge; enabling it is idempotent and audited.
    knowledge = await ensure_knowledge_enabled(db, authorized=authorized, actor_id=current_user.id)
    return await describe_connector(db, row) | {"knowledge": knowledge}


# Before ``/{connector_key}``: a provider's fixed path is never read as a connector key.
include_connector_routes(router)


@router.get("/{connector_key}")
async def get_workspace_connector(
    workspace_id: str,
    connector_key: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """One connector's status: configuration, schedule, freshness, last run (and, per kind, e.g. its ACL state)."""
    authorized = await authorize_source(db, current_user, workspace_id, author=False)
    return await describe_connector(db, await require_connector(db, authorized, connector_key))


@router.delete("/{connector_key}")
async def delete_workspace_connector(
    workspace_id: str,
    connector_key: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Stop the schedule and remove the connector; the sources it already synced stay in the ledger."""
    authorized = await authorize_source(db, current_user, workspace_id, author=True)
    await require_connector(db, authorized, connector_key)
    try:
        return await delete_connector(db, authorized=authorized, connector_key=connector_key, actor_id=current_user.id)
    except SyncRefusedError as error:
        raise source_refusal(error.reason) from None
    except EvidenceLedgerError as error:
        raise evidence_http_error(error) from None


@router.post("/{connector_key}/runs")
async def run_workspace_connector(
    workspace_id: str,
    connector_key: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Run one bounded sync now and answer its report."""
    authorized = await authorize_source(db, current_user, workspace_id, author=True)
    row = await require_connector(db, authorized, connector_key)
    # Before the run projects anything, Knowledge is enabled (idempotent, audited).
    knowledge = await ensure_knowledge_enabled(db, authorized=authorized, actor_id=current_user.id)
    try:
        runtime = get_evidence_runtime()
        run = await run_connector(db, runtime=runtime, authorized=authorized, row=row, actor_id=current_user.id)
    except SyncRefusedError as error:
        raise source_refusal(error.reason) from None
    except EvidenceLedgerError as error:
        raise evidence_http_error(error) from None
    return describe_run(run) | {"knowledge": knowledge}


@router.get("/{connector_key}/runs/last")
async def last_workspace_connector_run(
    workspace_id: str,
    connector_key: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """The last run with its per-item outcomes (bounded; a withheld item is listed without its title)."""
    authorized = await authorize_source(db, current_user, workspace_id, author=False)
    row = await require_connector(db, authorized, connector_key)
    return {"connector_key": row.connector_key, "run": describe_run(await last_run(db, row), with_outcomes=True)}
