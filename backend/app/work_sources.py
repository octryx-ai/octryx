"""The Work sources this host installs: the shipped adapters and those of trusted installed Python packages."""

from __future__ import annotations

import logging
from importlib.metadata import entry_points
from typing import Any

from .connector_registry import providers

logger = logging.getLogger(__name__)

# A package's metadata: <source_type> = "<package.module>:<its SourceEntry, with the generic task type>"
ENTRY_POINT_GROUP = "octryx.work_sources"

# source type, label, scheduled task type, ``package.module:ATTRIBUTE``
SHIPPED_WORK_SOURCES = tuple((p.key, p.label, *p.work) for p in providers().values() if p.work)


def module_absent(exc: ModuleNotFoundError, module: str) -> bool:
    # A module the adapter itself imports in vain is a broken adapter, never an absent one.
    return bool(exc.name) and f"{module}.".startswith(f"{exc.name}.")


def installed_work_sources() -> list[tuple[str, Any]]:
    found = []
    for point in sorted(entry_points(group=ENTRY_POINT_GROUP), key=lambda point: (point.name, point.value)):
        try:
            found.append((point.name, point.load()))
        except ModuleNotFoundError as exc:
            if not module_absent(exc, point.module):
                raise
            logger.warning("work_source_package_missing name=%s module=%s", point.name, point.module)
    return found


__all__ = ["ENTRY_POINT_GROUP", "SHIPPED_WORK_SOURCES", "installed_work_sources", "module_absent"]
