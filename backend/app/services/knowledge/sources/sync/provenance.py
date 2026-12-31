"""Bind provenance to the actual read connection, never a base URL in the response."""

from __future__ import annotations

from ...adapters.provider_hooks import origin_providers
from .contract import SourceItem


def item_instance(kind: str, item: SourceItem) -> str | None:
    if not item.read_base:
        return None
    origin = origin_providers().get(kind)
    normalize = getattr(origin, "instance", None)
    return normalize(item.read_base) if normalize else None


def scope_connection(scoped, space_key: str):
    wanted = str(space_key or "").upper()
    ref = next((ref for key, ref in scoped.by_key.items() if str(key).upper() == wanted), None)
    if ref is not None:
        return scoped.connections.get(ref)
    return scoped.single


__all__ = ["item_instance", "scope_connection"]
