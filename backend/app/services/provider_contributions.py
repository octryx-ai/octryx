"""What the installed provider packages add to a service package: ``<package>.<provider key>_<kind>:<KIND>``."""

from __future__ import annotations

from typing import Any

from app.connector_registry import installed, providers, resolve


def contributions(package: str, kind: str) -> dict[str, Any]:
    # Only installed providers are asked, so an absent one is neither imported nor named.
    found = {}
    for key in providers():
        module = f"{package}.{key}_{kind}"
        if installed(module):
            found[key] = resolve(f"{module}:{kind.upper()}")
    return found


__all__ = ["contributions"]
