from __future__ import annotations

from pydantic import Field

from app.services.knowledge.sources.sync.contract import SourceConnector
from app.services.knowledge.sources.sync.provider_contract import (
    BuildRequest,
    BuiltInFields,
    ConnectorKind,
    ScopeFields,
    within_allowlist,
)
from app.services.knowledge.sources.sync.servicenow import ServiceNowConnector
from app.services.knowledge.sources.sync.servicenow_connection import ServiceNowConnection, servicenow_connection
from app.services.knowledge.sources.sync.servicenow_scope import scope_tables, validate_servicenow_scope
from app.services.knowledge.sources.sync.servicenow_scripted_source import ServiceNowScriptedConnector


def _servicenow(request: BuildRequest) -> SourceConnector:
    scope = request.scope
    # A Scripted REST connection reads its configured endpoints instead of the Table API.
    factory = (
        ServiceNowScriptedConnector if getattr(request.connection, "api", None) is not None else ServiceNowConnector
    )
    return factory(
        request.connection,
        knowledge_bases=tuple(scope.get("knowledge_bases") or ()),
        tables=tuple(scope.get("tables") or ()),
        article_filter=scope.get("article_query"),
        record_filter=scope.get("record_query"),
        transport=request.transport,
    )


def _configure(fields: BuiltInFields) -> ScopeFields:
    return ScopeFields(validate_servicenow_scope(
        knowledge_bases=fields.get("knowledge_bases"), tables=fields.get("tables"),
        article_query=fields.get("article_query"), record_query=fields.get("record_query"),
    ))


def _items(scope: dict) -> tuple[str, ...]:
    return tuple(str(key) for key in scope_tables(scope))


def _within(scope: dict, connection: ServiceNowConnection) -> bool:
    return within_allowlist(scope_tables(scope), connection.allowed_scopes, unlisted=True)


KIND = ConnectorKind(
    "servicenow",
    _servicenow,
    pinnable=True,
    fields={
        # Knowledge base sys_ids and record tables, each narrowed by an optional encoded query.
        "knowledge_bases": (list[str] | None, Field(default=None, max_length=20)),
        "tables": (list[str] | None, Field(default=None, max_length=2)),
        "article_query": (str | None, Field(default=None, max_length=500)),
        "record_query": (str | None, Field(default=None, max_length=500)),
    },
    configure=_configure,
    connect=servicenow_connection,
    items=_items,
    within=_within,
)
