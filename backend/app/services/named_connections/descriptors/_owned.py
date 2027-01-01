"""The descriptor an installed pack owns, behind the module address its manifest names."""

from __future__ import annotations

from app.connector_registry import provider_modules

from ..descriptor import ConnectorDescriptor

COMPONENT = "connection"


def owned(attribute: str) -> ConnectorDescriptor:
    module = (
        provider_modules(COMPONENT, point="connections.descriptor").get(attribute.lower())
        if attribute.isupper()
        else None
    )
    if module is None:
        raise AttributeError(f"No installed connector provides {attribute!r}")
    return module.DESCRIPTOR


__all__ = ["COMPONENT", "owned"]
