"""Canonical package exports for session service modules."""

from __future__ import annotations

import importlib

from ..session_workspace import workspace, workspace_restore, workspace_storage, workspace_sync

_PUBLIC_MODULES = frozenset(
    {
        "api",
        "collaboration",
        "run_state",
        "stream",
    }
)


def __getattr__(name: str):
    if name in _PUBLIC_MODULES:
        module = importlib.import_module(f"{__name__}.{name}")
        globals()[name] = module
        return module
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__() -> list[str]:
    return sorted(set(globals()) | _PUBLIC_MODULES)


__all__ = [*sorted(_PUBLIC_MODULES), "workspace", "workspace_restore", "workspace_storage", "workspace_sync"]
