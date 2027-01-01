from __future__ import annotations

from typing import Any

from app.services.knowledge.sources.sync.contract import REASON_CONNECTOR_KIND_UNKNOWN, ConnectorError, SourceConnector
from app.services.knowledge.sources.sync.provider_contract import BuildRequest, ConnectorKind


def _custom_rest(request: BuildRequest) -> SourceConnector:
    from app.services.knowledge.sources.sync.rest_source import RestKnowledgeConnector

    if request.db is None:
        raise ConnectorError(REASON_CONNECTOR_KIND_UNKNOWN)  # it reads through the executor's session, never without
    return RestKnowledgeConnector(
        request.connection,
        scope=request.scope,
        db=request.db,
        project_id=request.row.project_id,
        actor_id=request.actor_id,
    )


def _validate_rest(scope: object, mapping: object) -> dict:
    from app.services.knowledge.sources.sync.rest_config import validate_rest_scope

    return validate_rest_scope(scope, mapping)


async def _resolve_rest(db: Any, project_id: str, scope: dict) -> Any:
    from app.services.knowledge.sources.sync.rest_connection import resolve_rest_connection

    return await resolve_rest_connection(db, project_id, scope)


def _within_rest(scope: dict, connection: Any) -> bool:
    from app.services.knowledge.sources.sync.rest_connection import rest_scope_within

    return rest_scope_within(scope, connection)


async def _describe_rest(db: Any, row: Any) -> dict:
    from app.services.knowledge.sources.sync.rest_preview import describe_rest_source

    return await describe_rest_source(db, row)


def _connector_routes() -> Any:
    from app.connector_packs.custom_rest.routes import connector_router

    return connector_router


def _workspace_routes() -> Any:
    from app.connector_packs.custom_rest.routes import workspace_router

    return workspace_router


KIND = ConnectorKind(
    "custom_rest",
    _custom_rest,
    # The generic configuration objects, validated and size-capped by ``rest_config.py``.
    fields={"scope": (dict | None, None), "mapping": (dict | None, None)},
    connector_routes=_connector_routes,
    workspace_routes=_workspace_routes,
    validate=_validate_rest,
    resolve=_resolve_rest,
    within=_within_rest,
    describe=_describe_rest,
)
