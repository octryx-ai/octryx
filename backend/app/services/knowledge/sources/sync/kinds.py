"""Composition of Knowledge source factories from installed providers."""

from __future__ import annotations

from octryx_connectors.provider import resolve

from app.connector_registry import provider_modules, providers

from .contract import REASON_CONNECTOR_KIND_UNKNOWN, ConnectorError
from .provider_contract import BuildRequest, ConnectorKind


def _installed_kinds() -> dict[str, ConnectorKind]:
    sources = provider_modules(point="knowledge.source")
    kinds = {}
    for spec in sorted(providers().values(), key=lambda p: p.knowledge_order):
        if spec.key in sources:
            if spec.knowledge:
                raise ValueError(f"Duplicate knowledge source for {spec.key}")
            kinds[spec.key] = sources[spec.key].KIND
        elif spec.knowledge:
            kinds[spec.key] = resolve(spec.knowledge)
    return kinds


KINDS = _installed_kinds()


def connector_kind(kind: object) -> ConnectorKind:
    # Never another kind's connector.
    entry = KINDS.get(kind) if isinstance(kind, str) else None
    if entry is None:
        raise ConnectorError(REASON_CONNECTOR_KIND_UNKNOWN)
    return entry


def pinnable_kinds() -> frozenset[str]:
    return frozenset(kind for kind, entry in KINDS.items() if entry.pinnable)


__all__ = ["KINDS", "BuildRequest", "ConnectorKind", "connector_kind", "pinnable_kinds"]
