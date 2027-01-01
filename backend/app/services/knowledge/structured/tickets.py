"""Ticket keys from the workspace profile and explicitly scoped record providers."""

from __future__ import annotations

import re
from collections import defaultdict
from functools import cache

from sqlalchemy import select

from app.compatibility.knowledge import HISTORICAL_TICKET_TYPES

from ....models.project.knowledge_source_sync import KnowledgeSourceConnector
from ..adapters.provider_hooks import record_providers
from .profile_types import StructuredProfile

Patterns = tuple[tuple[str, re.Pattern[str]], ...]


@cache
def _owners() -> dict[str, str]:
    owners = {}
    for kind, provider in record_providers().items():
        types = tuple(getattr(provider, "TICKET_TYPES", ()))
        if getattr(provider, "PROFILE_TICKETS", False):
            types += ("",)
        for node_type in types:
            if node_type in owners:
                raise ValueError("Ambiguous ticket node ownership")
            owners[node_type] = kind
    return owners


def ticket_types() -> tuple[str, ...]:
    # Navigation must still recognise stored records after the source is uninstalled.
    return tuple(sorted(set(HISTORICAL_TICKET_TYPES).union(filter(None, _owners()))))


def ticket_key(node_type: str, number: str) -> str:
    owners = _owners()
    kind = owners.get(node_type, owners.get("", "ticket"))
    return f"{kind}:{number}"


async def _scoped_patterns(context) -> Patterns:
    builders = {kind: module.scoped_patterns for kind, module in record_providers().items()
                if kind in context.profile.ops_connector_kinds and hasattr(module, "scoped_patterns")}
    if not builders:
        return ()
    connector = KnowledgeSourceConnector
    rows = await context.db.execute(
        select(connector.kind, connector.scope).where(
            connector.project_id == context.project_id, connector.kind.in_(tuple(builders))
        )
    )
    scopes = defaultdict(list)
    for kind, scope in rows:
        if isinstance(scope, dict):
            scopes[kind].append(scope)
    patterns = []
    for kind, build in builders.items():
        for node_type, pattern in build(scopes[kind]):
            if _owners().get(node_type) != kind:
                raise ValueError("Ticket pattern does not belong to this record provider")
            patterns.append((node_type, pattern))
    return tuple(patterns)


async def scoped_patterns(context) -> Patterns:
    if "ticket_patterns" not in context.memo:
        context.memo["ticket_patterns"] = await _scoped_patterns(context)
    return context.memo["ticket_patterns"]


def ticket_mentions(text: str, profile: StructuredProfile, patterns: Patterns | None) -> list[tuple[str, str, int]]:
    found: dict[tuple[str, str], int] = {}
    for node_type, pattern in (*profile.ticket_patterns, *(patterns or ())):
        for match in pattern.finditer(text):
            found.setdefault((node_type, match.group(0)), match.start())
    items = [(kind, number, offset) for (kind, number), offset in found.items()]
    return sorted(items, key=lambda item: (item[2], item[1]))


def find_tickets(text: str, profile: StructuredProfile, patterns: Patterns | None) -> list[tuple[str, str]]:
    return [(kind, number) for kind, number, _ in ticket_mentions(text, profile, patterns)]
