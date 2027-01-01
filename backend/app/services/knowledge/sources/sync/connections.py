"""The Workspace connection a source kind reads with, from its existing tool configuration. The installed provider reads
its own configuration keys; Source Sync stores no credential."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.connector_auth.atlassian_modes import SCHEME_BASIC
from app.services.named_connections.workspace_routes import workspace_routes

from .....models.project.knowledge_source_sync import CONNECTOR_KIND_GIT_REPOSITORY
from ....connector_auth.atlassian import AtlassianCredential, resolve_credential
from ....connector_auth.oidc_client_credentials import OidcClientCredentials
from ....connector_auth.oidc_token_cache import OidcBearerAuth
from ....named_connections.unbound_default import apply_default
from ....secret import resolve_secret_refs
from ....tool_config import get_tool_config
from ....tool_config.connection_fields import global_config_for_scope, sets_connection_identity
from ...ledger.errors import InvalidEvidenceRequestError
from ..source_url import normalize_source_url
from .contract import REASON_CONNECTION_NOT_CONFIGURED, REASON_OWN_CONNECTION_INCOMPLETE, ConnectorError

_SOURCE_SYNC = "knowledge.source_sync"


@dataclass(frozen=True, slots=True)
class SourceConnection:
    kind: str
    base_url: str
    principal: str = field(repr=False)
    secret: str = field(repr=False)
    allowed_scopes: frozenset[str] | None = None
    scheme: str = SCHEME_BASIC
    oidc: OidcClientCredentials | None = None
    # The provider's own page allow and exclude rules, when it has any.
    page_rules: tuple[Any, ...] = ()

    def auth_headers(self) -> dict[str, str]:
        credential = AtlassianCredential(self.kind, None, self.scheme, self.principal, self.secret)
        return {**credential.headers(), "Accept": "application/json"}

    def http_auth(self, transport: httpx.AsyncBaseTransport | None = None) -> httpx.Auth | None:
        return OidcBearerAuth(self.oidc, transport=transport) if self.oidc is not None else None


@dataclass(frozen=True, slots=True)
class PublicGitConnection:
    kind: str = CONNECTOR_KIND_GIT_REPOSITORY


def source_connection(kind: str, config: dict, *, url_key: str) -> SourceConnection | None:
    # The URL and the credential of the connector's auth mode, exactly as its tools resolve them
    # (``services/connector_auth/atlassian.py``). The provider adds its allowlist.
    credential = resolve_credential(kind, config)
    try:
        base_url = normalize_source_url(str(config.get(url_key) or "").strip().rstrip("/"))
    except InvalidEvidenceRequestError:
        base_url = None
    if base_url is None or credential is None:
        return None
    return SourceConnection(
        kind=kind,
        base_url=base_url,
        principal=credential.principal,
        secret=credential.secret,
        # Nothing is allowed until the provider reads its allowlist.
        allowed_scopes=frozenset(),
        scheme=credential.scheme,
        oidc=credential.oidc,
    )


async def merged_tool_config(db: AsyncSession, kind: str, project_id: str) -> dict | None:
    project_entry = await get_tool_config(db, kind, project_id)
    if project_entry is None or not project_entry.is_active:
        return None
    merged: dict = {}
    global_entry = await get_tool_config(db, kind, None)
    if global_entry is not None and global_entry.is_active and global_entry.config:
        global_config = await resolve_secret_refs(db, global_entry.config, tool_name=kind, project_id=None,
                                                  purpose=_SOURCE_SYNC)
        # The credential unit is never mixed across scopes (connection_fields.py).
        merged.update(global_config_for_scope(kind, global_config, project_entry.config))
    if project_entry.config:
        merged.update(await resolve_secret_refs(db, project_entry.config, tool_name=kind, project_id=project_id,
                                                   purpose=_SOURCE_SYNC))
    # The default connection (the one available connection that binds no key) replaces the entry's unit.
    default = (await workspace_routes(db, project_id, (kind,), secrets=False)).default_of(kind)
    return await apply_default(db, merged, default) if default is not None else merged


async def _unusable_reason(db: AsyncSession, kind: str, project_id: str) -> str:
    entry = await get_tool_config(db, kind, project_id)
    own = entry is not None and sets_connection_identity(kind, entry.config)
    return REASON_OWN_CONNECTION_INCOMPLETE if own else REASON_CONNECTION_NOT_CONFIGURED


async def resolve_connection(db: AsyncSession, *, kind: str, project_id: str, scope: dict | None = None) -> Any:
    from .kinds import connector_kind  # the registry imports the connectors, which import this module

    entry = connector_kind(kind)  # a kind whose provider is not installed is refused by name
    if entry.resolve is not None:
        # A kind with a connection of its own (a REST definition, a public host), never only a tool configuration.
        return await entry.resolve(db, project_id, dict(scope or {}))
    config = await merged_tool_config(db, kind, project_id) if entry.connect is not None else None
    if entry.connect is None or config is None:
        raise ConnectorError(REASON_CONNECTION_NOT_CONFIGURED)
    connection = entry.connect(config)
    if connection is None:
        raise ConnectorError(await _unusable_reason(db, kind, project_id))
    return connection


def connection_from_config(kind: str, config: dict) -> Any | None:
    from .kinds import connector_kind

    entry = connector_kind(kind)
    if entry.connect is None:
        return None
    try:
        return entry.connect(config)
    except ConnectorError as error:
        if error.reason == REASON_CONNECTION_NOT_CONFIGURED:
            return None
        raise


__all__ = [
    "PublicGitConnection",
    "SourceConnection",
    "connection_from_config",
    "merged_tool_config",
    "resolve_connection",
    "source_connection",
]
