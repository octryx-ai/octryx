"""Which tool definitions the installed providers allow, and the schemas they contribute to shared domains."""

from __future__ import annotations

import copy
from collections.abc import Callable
from functools import cache, wraps

from app.connector_registry import provider_modules, providers

from ..tool_contracts.classification import CONNECTOR_PROVIDER_BY_TOOL

Getter = Callable[[], dict[str, dict]]


@cache
def _registered_tools() -> frozenset[str]:
    return frozenset(tool for provider in providers().values() for _, tool, _ in provider.tools)


def is_installed(name: str) -> bool:
    owner = CONNECTOR_PROVIDER_BY_TOOL.get(name)
    return owner is None or name in _registered_tools() or owner in providers()


def installed_only(getter: Getter) -> Getter:
    # The getter without the definitions of connector tools whose provider is not installed.

    @wraps(getter)
    def installed() -> dict[str, dict]:
        return {name: definition for name, definition in getter().items() if is_installed(name)}

    return installed


def contributed(domain: str) -> dict[str, dict]:
    # A copy of the schemas the installed providers' ``definitions`` modules add to one domain.
    result: dict[str, dict] = {}
    modules = provider_modules("definitions", point="tools.definitions").values()
    ordered = [(position, block) for module in modules
               for key, position, block in getattr(module, "ORDERED", ()) if key == domain]
    sources = [block for _, block in sorted(ordered, key=lambda row: row[0])]
    sources.extend(module.DEFINITIONS.get(domain, {}) for module in modules)
    for contribution in sources:
        for name, definition in contribution.items():
            if name in result:
                raise ValueError(f"Duplicate tool definition: {name}")
            result[name] = copy.deepcopy(definition)
    return result


__all__ = ["contributed", "installed_only", "is_installed"]
