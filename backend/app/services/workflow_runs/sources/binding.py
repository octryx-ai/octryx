"""Which sources a Workspace reads from, with each one's settings, as its admin binds them. A flow names only bound
sources, and every run checks the binding again before it reads, so unbinding stops the flows that use it."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ....models import Project
from .contract import SourceContractError, registered_source, source_admits, source_settings
from .trigger import ALWAYS_BOUND

FLOWS_KEY = "flows"
BINDINGS_KEY = "sources"


def bindings(project: Project | None) -> dict[str, dict[str, Any]]:
    flows = dict(dict(project.config or {}).get(FLOWS_KEY) or {}) if project is not None else {}
    raw = flows.get(BINDINGS_KEY)
    return {str(key): dict(value) for key, value in raw.items() if isinstance(value, dict)} if isinstance(
        raw, dict) else {}


def bound_keys(project: Project | None) -> set[str]:
    return set(bindings(project)) | ALWAYS_BOUND


def _with_bindings(project: Project, changed: dict[str, dict[str, Any]]) -> None:
    flows = dict(dict(project.config or {}).get(FLOWS_KEY) or {})
    project.config = {**dict(project.config or {}), FLOWS_KEY: {**flows, BINDINGS_KEY: changed}}


def bind_source(project: Project, key: str, raw_settings: Any, config: dict[str, Any]) -> dict[str, Any]:
    registered_source(key)
    settings = source_settings(key, raw_settings)
    source_admits(key, config, settings)
    _with_bindings(project, {**bindings(project), key: settings})
    return settings


def unbind_source(project: Project, key: str) -> None:
    _with_bindings(project, {name: value for name, value in bindings(project).items() if name != key})


async def bound_settings(db: AsyncSession, workspace_id: str | None, key: str) -> dict[str, Any]:
    if key in ALWAYS_BOUND:
        return {}
    bound = bindings(await db.get(Project, workspace_id) if workspace_id else None)
    if key not in bound:
        raise SourceContractError("source_unbound", f"The source '{key}' is not connected to this Workspace.")
    registered_source(key)
    return bound[key]


def flow_sources(definition: dict[str, Any]) -> list[str]:
    from ..platform.catalog import SOURCE_LIST

    return [str(dict(dict(node.get("config") or {}).get("params") or {}).get("source") or "")
            for node in definition.get("nodes") or [] if isinstance(node, dict)
            and dict(node.get("config") or {}).get("action") == SOURCE_LIST]


def unbound_sources(project: Project, definition: dict[str, Any]) -> list[str]:
    bound = bindings(project)
    return sorted({key for key in flow_sources(definition) if key not in bound and key not in ALWAYS_BOUND})


__all__ = ["bind_source", "bindings", "bound_keys", "bound_settings", "flow_sources", "unbind_source",
           "unbound_sources"]
