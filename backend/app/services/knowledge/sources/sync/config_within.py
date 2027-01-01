"""Whether a configured scope lies inside its Workspace connection's own allowlist (``config.py`` module doc)."""

from __future__ import annotations

from typing import Any

from .kinds import KINDS


def scope_within_connection(kind: str, scope: dict, connection: Any) -> bool:
    entry = KINDS.get(kind)
    # Without its provider, or without a rule of its own, nothing may read the scope.
    if entry is None or entry.within is None or connection.kind != kind:
        return False
    return entry.within(scope, connection)
