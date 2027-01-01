"""Discover the installed native provider packages without importing any network client."""

from __future__ import annotations

import logging
from functools import cache, lru_cache
from importlib import import_module
from importlib.metadata import entry_points
from importlib.util import find_spec
from pathlib import Path
from pkgutil import iter_modules

from octryx_connectors import discover
from octryx_connectors.provider import Provider, resolve

PACKS = Path(__file__).with_name("connector_packs")


def _candidates():
    for _, name, package in sorted(iter_modules([str(PACKS)]), key=lambda entry: entry.name):
        if not package or name.startswith("_"):
            continue
        yield name, import_module(f"app.connector_packs.{name}").PROVIDER
    for point in sorted(entry_points(group="octryx.providers"), key=lambda item: item.name):
        yield point.name, point.load()


@cache
def providers() -> dict[str, Provider]:
    result = {}
    owners = {}
    for name, spec in _candidates():
        if name in result:
            raise ValueError(f"Duplicate native provider {name}")
        if not isinstance(spec, Provider) or spec.key != name:
            raise ValueError(f"Invalid provider package {name}")
        for _, tool, _ in spec.tools:
            if tool in owners:
                raise ValueError(f"Duplicate connector tool {tool}")
            owners[tool] = name
        result[name] = spec
    while missing := [key for key, p in result.items() if p.requires_any and not result.keys() & set(p.requires_any)]:
        for key in missing:
            logging.getLogger(__name__).warning(
                "Inactive provider %s requires one of %s", key, result[key].requires_any)
            del result[key]
    installed = set(result)
    return {key: spec.for_installation(installed) for key, spec in sorted(result.items(), key=lambda row: row[1].order)}


@lru_cache(maxsize=None, typed=True)
def provider_modules(component: str = "", *, point: str | None = None, version: int = 1):
    """Resolve an SDK contract. A conventional component is only a fallback for older packages."""
    if not component and not point:
        raise ValueError("Missing extension point")
    if type(version) is not int or version < 1 or (not point and version != 1):
        raise ValueError("Invalid extension version")
    modules = {point.name: point.module for point in entry_points(group="octryx.providers")}
    found = {}
    for key, spec in providers().items():
        target = component
        if point is not None:
            target = spec.extension(point, version)
            if target is None:
                if spec.extensions or version != 1 or not component:
                    continue
                target = component
        package = modules.get(key, f"app.connector_packs.{key}")
        name = f"{package}.{target}"
        if find_spec(name) is not None:
            found[key] = import_module(name)
        elif point is not None and spec.extensions:
            raise ValueError(f"Missing {point} v{version} module for {key}")
    return found


def field_normalizer(tool: str):
    for provider in providers().values():
        for name, target in provider.normalizers:
            if name == tool:
                return resolve(target)
    return None


def provider_paths(namespace: str):
    """Keep the public module names stable while each installed wheel owns its files."""
    relative = namespace.split(".")[1:]
    modules = {point.name: point.module for point in entry_points(group="octryx.providers")}
    for key in providers():
        module = modules.get(key, f"app.connector_packs.{key}")
        root = Path(import_module(module).__file__).parent
        directory = root.joinpath("runtime", *relative)
        if directory.is_dir():
            yield str(directory)


def packages(reserved=()):
    def rejected(key, reason):
        logging.getLogger(__name__).error("Ignoring connector %r (%s)", key, reason)

    return discover(reserved={*providers(), *reserved, "platform"}, on_error=rejected)


def installed(target: str) -> bool:
    module = target.partition(":")[0]
    try:
        spec = find_spec(module)
    except ModuleNotFoundError as exc:
        if exc.name and (module + ".").startswith(exc.name + "."):
            return False
        raise
    return spec is not None and spec.origin is not None


def classes(*, start=0, end=10**6, key=None, mcp=False):
    entries = []
    for spec in providers().values():
        if key is not None and spec.key != key:
            continue
        for pos, name, target in spec.tools:
            if start <= pos < end and (not mcp or name in spec.mcp):
                entries.append((pos, name, target))
    result = []
    for _, name, target in sorted(entries):
        if not installed(target):
            raise ValueError(f"Missing implementation for installed tool {name}")
        cls = resolve(target)
        if cls.name != name:
            raise ValueError(f"Unexpected connector tool {name}")
        result.append(cls)
    return result


def normalize_event(key, payload, scope):
    spec = providers().get(key)
    if spec is not None:
        if spec.extensions:
            module = provider_modules(point="events.normalize").get(key)
            return module.normalize(payload, watcher_scope=scope) if module else {}
        return resolve(spec.events)(payload, watcher_scope=scope) if spec.events else {}
    if key.startswith("sdk."):
        package = packages().get(key[4:])
        if package is None or not package.events:
            raise ValueError("Connector event source unavailable")
        return {**package.events.normalize(payload), "scope": scope}
    return {}


def mcp_classes(key):
    provider = providers().get(key)
    if provider is None or not provider.mcp:
        return ()
    choices = {cls.name: cls for cls in classes(key=key, mcp=True)}
    if not set(provider.mcp) <= choices.keys():
        return ()
    return tuple(choices[name] for name in provider.mcp)
