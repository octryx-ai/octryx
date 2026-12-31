from __future__ import annotations

import re
from dataclasses import replace
from typing import Any

from pydantic import Field

from app.services.jira_connector.jql import jql_is_balanced
from app.services.knowledge.ledger.errors import InvalidEvidenceRequestError
from app.services.knowledge.sources.sync.connections import SourceConnection, source_connection
from app.services.knowledge.sources.sync.contract import SourceConnector
from app.services.knowledge.sources.sync.jira import JiraConnector
from app.services.knowledge.sources.sync.jira_release_config import (
    RELEASE_SYNC_OFF,
    load_release_config,
    release_sync_state,
    validate_release_config,
)
from app.services.knowledge.sources.sync.provider_contract import (
    BuildRequest,
    BuiltInFields,
    ConnectorKind,
    ScopeFields,
    scope_keys,
    within_allowlist,
)

MAX_JQL_CHARS = 500
_PROJECT_KEY = re.compile(r"^[A-Z][A-Z0-9_]{0,49}$")
_ORDER_BY = re.compile(r"\border\s+by\b", re.IGNORECASE)


def _jira(request: BuildRequest) -> SourceConnector:
    scope = request.scope
    return JiraConnector(
        request.connection,
        project_keys=tuple(scope.get("project_keys") or ()),
        jql_filter=scope.get("jql"),
        releases=load_release_config(scope),
        transport=request.transport,
    )


def _jql(raw: object) -> str | None:
    if raw is None or (type(raw) is str and not raw.strip()):
        return None
    if type(raw) is not str or len(raw) > MAX_JQL_CHARS or any(ord(ch) < 32 for ch in raw):
        raise InvalidEvidenceRequestError()
    if _ORDER_BY.search(raw) or not jql_is_balanced(raw):
        # An unbalanced quote or parenthesis could break out of the project clause.
        raise InvalidEvidenceRequestError()
    return raw.strip()


def _configure(fields: BuiltInFields) -> ScopeFields:
    keys = scope_keys(fields.get("project_keys"), _PROJECT_KEY, upper=True)
    scope: dict[str, object] = {"project_keys": list(keys), "jql": _jql(fields.get("jql"))}
    release_config = validate_release_config(fields.get("releases"), project_keys=keys)
    if release_config is not None:
        # Release notes per Jira version (``jira_release_config.py``); absent means off.
        scope["releases"] = release_config
    return ScopeFields(scope)


def _allowed_projects(config: dict) -> frozenset[str] | None:
    raw = config.get("jira_allowed_projects")
    if raw is None:
        return None
    items = raw if isinstance(raw, list) else str(raw).replace(",", " ").split()
    return frozenset(str(item).strip().upper() for item in items if str(item).strip()) or None


def _connect(config: dict) -> SourceConnection | None:
    connection = source_connection("jira", config, url_key="jira_url")
    return None if connection is None else replace(connection, allowed_scopes=_allowed_projects(config))


def _items(scope: dict) -> tuple[str, ...]:
    return tuple(str(key) for key in scope.get("project_keys") or ())


def _within(scope: dict, connection: SourceConnection) -> bool:
    return within_allowlist(_items(scope), connection.allowed_scopes, unlisted=True)


async def _describe(db: Any, row: Any) -> dict:
    # off, active (with its project -> product mapping) or needs_configuration (no product).
    return {"release_sync": release_sync_state(dict(row.scope or {}))}


def _run_facts(scope: dict) -> dict:
    # Whether a run synced releases, or why not (needs_configuration); nothing when it is off.
    release = release_sync_state(scope)
    return {} if release["state"] == RELEASE_SYNC_OFF else {"release_sync": release}


KIND = ConnectorKind(
    "jira",
    _jira,
    pinnable=True,
    fields={
        "project_keys": (list[str] | None, Field(default=None, max_length=20)),
        "jql": (str | None, Field(default=None, max_length=MAX_JQL_CHARS)),
        # Release notes per Jira version (project -> product mapping, prefixes, sections).
        "releases": (dict | None, None),
    },
    configure=_configure,
    connect=_connect,
    items=_items,
    within=_within,
    describe=_describe,
    run_facts=_run_facts,
)
