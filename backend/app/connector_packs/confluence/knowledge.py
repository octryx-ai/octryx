from __future__ import annotations

from dataclasses import replace

from pydantic import Field

from app.connector_packs.confluence.signin import url_problem as confluence_cloud_url_problem
from app.services.confluence_connector.rules import PAGES_FIELD, normalize_page_rules
from app.services.knowledge.sources.sync.confluence import ConfluenceConnector
from app.services.knowledge.sources.sync.confluence_multi import multi_connection_connector
from app.services.knowledge.sources.sync.confluence_scope import SPACE_KEY, scope_space_keys, validate_page_trees
from app.services.knowledge.sources.sync.connections import SourceConnection, source_connection
from app.services.knowledge.sources.sync.contract import (
    ConnectorError,
    SourceConnector,
)
from app.services.knowledge.sources.sync.provider_contract import (
    BuildRequest,
    BuiltInFields,
    ConnectorKind,
    ScopeFields,
    scope_keys,
    within_allowlist,
)
from app.services.knowledge.sources.sync.scope_errors import InvalidPageTreeError

REASON_CONFLUENCE_CLOUD_URL_WITHOUT_WIKI = "confluence_cloud_url_without_wiki"
CODE_CONFLUENCE_ONLY = "page_trees_confluence_only"


def _confluence(request: BuildRequest) -> SourceConnector:
    scope = request.scope
    return ConfluenceConnector(
        request.connection,
        spaces=tuple(scope.get("spaces") or ()),
        page_trees=tuple(dict(tree) for tree in scope.get("page_trees") or ()),
        transport=request.transport,
    )


def _configure(fields: BuiltInFields) -> ScopeFields:
    spaces, page_trees = fields.get("spaces"), fields.get("page_trees")
    # Whole spaces, page trees, or both; without trees at least one space.
    tree_only = page_trees not in (None, []) and spaces in (None, [])
    keys = () if tree_only else scope_keys(spaces, SPACE_KEY, upper=False)
    scope: dict[str, object] = {"spaces": list(keys)}
    trees = validate_page_trees(page_trees, spaces=keys)
    if trees:
        scope["page_trees"] = trees
    return ScopeFields(scope)


def _allowed_spaces(config: dict) -> frozenset[str]:
    # The Confluence tools read nothing outside the enabled spaces; an empty list allows nothing.
    keys: set[str] = set()
    for entry in config.get("confluence_allowed_spaces") or []:
        if isinstance(entry, str):
            keys.add(entry.strip().upper())
        elif isinstance(entry, dict) and entry.get("enabled", True):
            keys.add(str(entry.get("space_key") or entry.get("key") or "").strip().upper())
    default_space = str(config.get("confluence_space_key") or "").strip().upper()
    if not keys and default_space:
        keys.add(default_space)
    return frozenset(key for key in keys if key)


def _connect(config: dict) -> SourceConnection | None:
    connection = source_connection("confluence", config, url_key="confluence_url")
    if connection is None:
        return None
    if confluence_cloud_url_problem(connection.base_url):
        # Refused at configure and run alike, never rewritten (same rule as the connection test).
        raise ConnectorError(REASON_CONFLUENCE_CLOUD_URL_WITHOUT_WIKI)
    return replace(connection, allowed_scopes=_allowed_spaces(config),
                   page_rules=normalize_page_rules(config.get(PAGES_FIELD)))


def _items(scope: dict) -> tuple[str, ...]:
    return tuple(str(key) for key in scope_space_keys(scope))


def _narrow(scope: dict, keys: set[str]) -> dict:
    return {
        "spaces": [space for space in scope.get("spaces") or () if str(space) in keys],
        "page_trees": [tree for tree in scope.get("page_trees") or () if str(tree.get("space_key") or "") in keys],
    }


def _within(scope: dict, connection: SourceConnection) -> bool:
    # A page tree's space must be allowed like a whole space.
    return within_allowlist(scope_space_keys(scope), connection.allowed_scopes, unlisted=False)


KIND = ConnectorKind(
    "confluence",
    _confluence,
    pinnable=True,
    build_multi=multi_connection_connector,
    fields={
        "spaces": (list[str] | None, Field(default=None, max_length=20)),
        # ``[{space_key, root_page_id}]``; validated with fixed codes (422).
        "page_trees": (list | None, None),
    },
    refusals={"page_trees": lambda: InvalidPageTreeError(CODE_CONFLUENCE_ONLY)},
    configure=_configure,
    connect=_connect,
    items=_items,
    narrow=_narrow,
    within=_within,
)
