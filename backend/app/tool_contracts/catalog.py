"""Combine the host and installed provider tool names in definition order."""

from app.optional_sdks import OFFICE_AVAILABLE

from . import provider_modules, providers
from .core_catalog import DOMAINS


def _catalog() -> dict[str, tuple[str, ...]]:
    domains = {}
    seen = set()
    catalogs = {key: m.DOMAINS for key, m in provider_modules("catalog", point="tools.catalog").items()}
    for key, blocks in [(None, DOMAINS), *catalogs.items()]:
        active = {row[1] for row in providers()[key].tools} if key else None
        for order, domain, entries in blocks:
            if key is None and not OFFICE_AVAILABLE and domain in {"office", "presentation", "document"}:
                continue
            names = domains.setdefault((order, domain), {})
            for position, name in entries:
                if active is not None and providers()[key].requires_any and name not in active:
                    continue
                if position in names or name in seen:
                    raise ValueError(f"Duplicate catalog entry for {name}")
                names[position] = name
                seen.add(name)
    return {domain: tuple(names[i] for i in sorted(names))
            for (_, domain), names in sorted(domains.items())}


TOOL_NAMES_BY_DOMAIN = _catalog()
BUILT_IN_TOOL_NAMES = frozenset(name for names in TOOL_NAMES_BY_DOMAIN.values() for name in names)

__all__ = ["BUILT_IN_TOOL_NAMES", "TOOL_NAMES_BY_DOMAIN"]
