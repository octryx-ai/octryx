"""The Work source registry: ``source_type`` -> its :class:`~.protocol.WorkIntakeSource`.
The host composes it on first use; a registered source is installed, not active in any Workspace."""

from __future__ import annotations

import importlib
import importlib.util
import sys
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from threading import RLock
from typing import Any

from fastapi import HTTPException
from octryx_connectors import Connector

from app.connector_registry import packages

from ....work_sources import SHIPPED_WORK_SOURCES, installed_work_sources, module_absent
from ..platform_items import PLATFORM_SOURCE_TYPE
from .protocol import WRITE_BACK_MEMBERS, WorkIntakeSource

GENERIC_SYNC_TASK_TYPE = "secure_work_work_intake_sync"
CODE_UNKNOWN_SOURCE = "intake_source_unknown"


class SyncTaskTypes(frozenset[str]):
    # The known sync task types; ``in`` also answers for the reserved names of a source that is not installed.
    # A stored task of a removed adapter stays an intake task and is refused as one: it never becomes an agent turn.

    def __contains__(self, task_type: object) -> bool:
        return super().__contains__(task_type) or (
            isinstance(task_type, str) and task_type.startswith("secure_work_") and task_type.endswith("_sync"))


class SourceRegistrationError(ValueError):
    pass


class SourceContractError(TypeError):
    pass


@dataclass(frozen=True, slots=True)
class SourceEntry:
    source_type: str
    label: str
    task_type: str
    module: str  # ``package.module:ATTRIBUTE`` of the implementation
    package: Connector | None = None


def _check_entry(entry: SourceEntry) -> None:
    source_type = entry.source_type
    if not source_type or source_type != source_type.strip().lower() or source_type == PLATFORM_SOURCE_TYPE:
        raise SourceRegistrationError(f"{source_type!r} is no source type: lower case, and not Work's own")
    if not entry.task_type:
        raise SourceRegistrationError(f"Work source {source_type!r} names no task type")
    module, _, attribute = entry.module.partition(":")
    if not module or module.startswith(".") or not attribute:
        raise SourceRegistrationError(f"Work source {source_type!r} needs 'package.module:ATTRIBUTE'")


def _available(entry: SourceEntry) -> bool:
    module = entry.module.partition(":")[0]
    if module in sys.modules:
        return True
    try:
        return importlib.util.find_spec(module) is not None
    except ModuleNotFoundError as exc:
        if module_absent(exc, module):
            return False
        raise


def _load(entry: SourceEntry) -> Any:
    module, _, attribute = entry.module.partition(":")
    source = getattr(importlib.import_module(module), attribute)
    if entry.package is not None:
        source = source(entry.package)
    if not isinstance(source, WorkIntakeSource) or source.source_type != entry.source_type:
        raise SourceContractError(f"{entry.module} is no WorkIntakeSource for {entry.source_type!r}")
    provided = [name for name in WRITE_BACK_MEMBERS if getattr(source, name, None) is not None]
    if provided and not all(callable(getattr(source, name, None)) for name in WRITE_BACK_MEMBERS):
        # A partial write-back would be previewed by another tracker's rules
        raise SourceContractError(f"{entry.module}: write-back needs all of {', '.join(WRITE_BACK_MEMBERS)}")
    return source


class SourceRegistry:
    def __init__(self, entries: Iterable[SourceEntry] = (), *,
                 compose: Callable[[], Iterable[SourceEntry]] | None = None) -> None:
        self._lock = RLock()
        self._compose = compose
        self._entries: dict[str, SourceEntry] = {}
        self._present: dict[str, bool] = {}
        self._loaded: dict[str, Any] = {}
        for entry in entries:
            self._entries = self._with(self._entries, entry)

    @staticmethod
    def _with(entries: dict[str, SourceEntry], entry: SourceEntry) -> dict[str, SourceEntry]:
        _check_entry(entry)
        known = entries.get(entry.source_type)
        if known is not None and known != entry:
            raise SourceRegistrationError(f"Work source {entry.source_type!r} is registered twice")
        if entry.task_type != GENERIC_SYNC_TASK_TYPE and any(
                other.task_type == entry.task_type and other.source_type != entry.source_type
                for other in entries.values()):
            raise SourceRegistrationError(f"task type {entry.task_type!r} belongs to another Work source")
        return {**entries, entry.source_type: entry}

    def _declared(self) -> dict[str, SourceEntry]:
        with self._lock:
            if self._compose is not None:
                entries = self._entries
                for entry in self._compose():
                    entries = self._with(entries, entry)
                # Only a whole composition counts: a refused one is refused again, never half used
                self._entries, self._compose = entries, None
            return self._entries

    def _is_present(self, entry: SourceEntry) -> bool:
        if entry.source_type not in self._present:
            self._present[entry.source_type] = _available(entry)
        return self._present[entry.source_type]

    def register(self, entry: SourceEntry) -> None:
        with self._lock:
            self._entries = self._with(self._declared(), entry)

    def declared_source_types(self) -> tuple[str, ...]:
        return tuple(self._declared())

    def source_types(self) -> tuple[str, ...]:
        return tuple(name for name, entry in self._declared().items() if self._is_present(entry))

    def entry_of(self, source_type: object) -> SourceEntry | None:
        entry = self._declared().get(str(source_type or "").strip().lower())
        return entry if entry is not None and self._is_present(entry) else None

    def source_for(self, source_type: object) -> Any | None:
        entry = self.entry_of(source_type)
        if entry is None:
            return None
        if entry.source_type not in self._loaded:
            self._loaded[entry.source_type] = _load(entry)
        return self._loaded[entry.source_type]

    def sync_task_types(self) -> SyncTaskTypes:
        return SyncTaskTypes({GENERIC_SYNC_TASK_TYPE, *(entry.task_type for entry in self._declared().values())})

    def entry_for_task_type(self, task_type: object) -> SourceEntry | None:
        return next((entry for entry in self._declared().values()
                     if entry.task_type == task_type and entry.task_type != GENERIC_SYNC_TASK_TYPE
                     and self._is_present(entry)), None)


def _host_entries() -> Iterator[SourceEntry]:
    for row in SHIPPED_WORK_SOURCES:
        yield SourceEntry(*row)
    existing = list(installed_work_sources())
    for key, spec in packages(name for name, _ in existing).items():
        if spec.work is not None:
            yield SourceEntry(key, spec.label, GENERIC_SYNC_TASK_TYPE, f"{__package__}.sdk_source:SdkSource", spec)
    for name, entry in existing:
        if not isinstance(entry, SourceEntry) or entry.source_type != name:
            raise SourceRegistrationError(f"entry point {name!r} must publish the SourceEntry of that source type")
        if entry.task_type != GENERIC_SYNC_TASK_TYPE:
            raise SourceRegistrationError(f"installed Work source {name!r} must use {GENERIC_SYNC_TASK_TYPE!r}")
        yield entry


def host_registry() -> SourceRegistry:
    return SourceRegistry(compose=_host_entries)


_active = host_registry()


@contextmanager
def use_registry(registry: SourceRegistry) -> Iterator[SourceRegistry]:
    # Process-wide: for tests, never per request
    global _active
    previous, _active = _active, registry
    try:
        yield registry
    finally:
        _active = previous


def register(entry: SourceEntry) -> None:
    _active.register(entry)


def source_types() -> tuple[str, ...]:
    return _active.source_types()


def declared_source_types() -> tuple[str, ...]:
    return _active.declared_source_types()


def entry_of(source_type: object) -> SourceEntry | None:
    return _active.entry_of(source_type)


def source_for(source_type: object) -> Any | None:
    return _active.source_for(source_type)


def require_source(source_type: object, *, field: str = "source_type") -> Any:
    source = source_for(source_type)
    if source is None:
        raise HTTPException(status_code=422, detail={
            "state": "invalid_request", "code": CODE_UNKNOWN_SOURCE, "field": field,
            "message": f"{field} must be one of: {', '.join(source_types())}"})
    return source


def sync_task_types() -> SyncTaskTypes:
    return _active.sync_task_types()


def entry_for_task_type(task_type: object) -> SourceEntry | None:
    return _active.entry_for_task_type(task_type)


__all__ = [
    "CODE_UNKNOWN_SOURCE",
    "GENERIC_SYNC_TASK_TYPE",
    "SourceContractError",
    "SourceEntry",
    "SourceRegistrationError",
    "SourceRegistry",
    "SyncTaskTypes",
    "declared_source_types",
    "entry_for_task_type",
    "entry_of",
    "host_registry",
    "register",
    "require_source",
    "source_for",
    "source_types",
    "sync_task_types",
    "use_registry",
]
