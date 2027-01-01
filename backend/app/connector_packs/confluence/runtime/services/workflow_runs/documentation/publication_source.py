"""The Knowledge source's side of a published page: its serving connection pin and the exact-version read."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ....models.project.knowledge_source_sync import KnowledgeSourceConnector
from ...confluence_connector.instance import confluence_instance
from ...knowledge.sources.sync import confluence as source
from ...knowledge.sources.sync.confluence import ConfluenceConnector
from ...knowledge.sources.sync.confluence_pinned import LEGACY_VIEW_PROFILE, PinnedViewRefusedError
from ...knowledge.sources.sync.contract import ConnectorError
from ...knowledge.sources.sync.provenance import scope_connection
from ...knowledge.sources.sync.scope_connections import resolve_scope_connections
from ...named_connections.contract import DEFAULT_CONNECTION_NAME
from ..platform.dispatch import CLASS_NOT_CONFIGURED, CLASS_PERMISSION
from .knowledge_proof import (
    CLASS_INDEX_TIMEOUT,
    CLASS_PARSE_FAILED,
    REASON_SOURCE_CONNECTION,
    REASON_SOURCE_INSTANCE,
    serving_connection_ref,
)


def publication_pin(page: dict[str, Any]) -> Callable[[Any], str]:
    # Same serving connection and instance, never endpoint equality alone.
    instance, space = str(page.get("instance") or ""), str(page.get("space_key") or "")
    expected = str(page.get("connection_id") or "")

    def pin(scoped: Any) -> str:
        connection = scope_connection(scoped, space)
        serving = confluence_instance(getattr(connection, "base_url", "")) if connection is not None else ""
        if not instance or serving != instance:
            return REASON_SOURCE_INSTANCE
        actual = serving_connection_ref(scoped, space)
        return "" if expected and actual == expected else REASON_SOURCE_CONNECTION

    return pin


async def pinned_reader(db: AsyncSession, row: KnowledgeSourceConnector, page: dict[str, Any], *,
                        transport: Any = None) -> tuple[ConfluenceConnector | None, str]:
    space = str(page.get("space_key") or "").upper()
    try:
        scoped = await resolve_scope_connections(db, kind=row.kind, project_id=row.project_id,
                                                 scope=dict(row.scope or {}), connection_id=row.connection_id)
    except ConnectorError as error:
        return None, f"the Knowledge source has no usable connection ({error.reason})"
    connection = scope_connection(scoped, space)
    ref = next((ref for key, ref in scoped.by_key.items() if str(key).upper() == space), None)
    if ref is None and len(set(scoped.by_key.values()) or set(scoped.connections)) == 1:
        ref = next(iter(set(scoped.by_key.values()) or set(scoped.connections)), DEFAULT_CONNECTION_NAME)
    if connection is None:
        return None, f"no connection of the Knowledge source serves the space {space}"
    if confluence_instance(connection.base_url) != page["instance"]:
        return None, f"the Knowledge source reads {space} from another instance than {page['instance']}"
    if str(ref or "") != page["connection_id"]:
        return None, f"the Knowledge source reads {space} through connection {ref}, not the published " \
                     f"{page['connection_id']}"
    return ConfluenceConnector(connection, spaces=(space,), transport=transport), ""


def pinned_refusal(error: PinnedViewRefusedError) -> tuple[str, str, dict[str, Any]]:
    facts: dict[str, Any] = {"pinned_read": error.reason, "source_reason": error.source_reason or None}
    if error.reason == source.PINNED_REFUSED_VERSION:
        facts["fetched_version"] = error.fetched_version
        return CLASS_INDEX_TIMEOUT, "the page answered at another version than the published one", facts
    if error.reason == source.PINNED_REFUSED_INSTANCE:
        return CLASS_NOT_CONFIGURED, "the S1 source read supports Confluence Cloud (*.atlassian.net/wiki) only", facts
    if error.reason == source.PINNED_REFUSED_READ:
        if error.source_reason == "source_unauthorized":
            return CLASS_PERMISSION, "the Knowledge connection may not read the published page", facts
        if error.source_reason in ("source_unavailable", "source_rate_limited"):
            return CLASS_INDEX_TIMEOUT, "Confluence was unavailable for the pinned read", facts
        return CLASS_PARSE_FAILED, "the legacy view read is unavailable for this page (profile removal " \
                                   "dependency, or the page is gone)", facts
    return CLASS_PARSE_FAILED, "the pinned read answered outside the legacy-view profile", facts


__all__ = ["LEGACY_VIEW_PROFILE", "PinnedViewRefusedError", "confluence_instance", "pinned_reader", "pinned_refusal",
           "publication_pin"]
