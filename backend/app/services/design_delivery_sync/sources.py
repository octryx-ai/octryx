"""The delivery sources of the installed providers; an absent provider has no source and nothing to call."""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from importlib import import_module
from typing import Any

from app import connector_registry

FetchFn = Callable[..., Awaitable[list[dict[str, Any]]]]


@dataclass(frozen=True, slots=True)
class DeliverySource:
    # What a provider's ``<key>_fetch`` module in this namespace declares as ``SOURCE``.

    label: str
    position: int
    # The keyword arguments naming the repository in a fetch call, or None for an unusable remote URL.
    repository: Callable[[str], dict[str, str] | None]
    # Source kind ("release", "checkpoint") to its fetch function.
    fetchers: Mapping[str, FetchFn]
    # Selected when a workflow names no provider.
    default: bool = False


def _source_modules() -> dict[str, Any]:
    names = {key: f"{__package__}.{key}_fetch" for key in connector_registry.providers()}
    return {key: import_module(name) for key, name in names.items() if connector_registry.installed(name)}


def delivery_sources() -> dict[str, DeliverySource]:
    found = {key: module.SOURCE for key, module in _source_modules().items()}
    return dict(sorted(found.items(), key=lambda row: row[1].position))


def default_providers() -> list[str]:
    return [key for key, source in delivery_sources().items() if source.default]


def source_attribute(name: str) -> Any:
    # A public name owned by an installed provider's source module, for the stable import paths.
    if name.startswith(("fetch_", "resolved_")):
        for module in _source_modules().values():
            if name in vars(module):
                return vars(module)[name]
    raise AttributeError(name)
