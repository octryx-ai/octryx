"""A flow whose every step runs on the platform itself (a Gather, a Compose, a person's confirmation, a Post) needs no
runner or device: its start resolves no runtime target, so such a flow runs where no runner is set up."""

from __future__ import annotations

from typing import Any

from ..graph import (
    NODE_APPROVAL,
    NODE_CONFIRMATION,
    NODE_DECISION,
    NODE_OUTCOME,
    NODE_PAUSE,
    NODE_PLATFORM_ACTION,
    NODE_START,
)
from ..platform.catalog import CHANNEL_POST, COMPOSE_BRIEF, SOURCE_LIST, TEAM_TRENDS, TEAM_WHO_DOES_WHAT

# Closed on purpose: a node kind or action not listed here may need a working copy or an agent, so it keeps a target.
PLATFORM_NODE_KINDS = frozenset({NODE_START, NODE_OUTCOME, NODE_CONFIRMATION, NODE_APPROVAL, NODE_DECISION, NODE_PAUSE})
PLATFORM_ACTIONS = frozenset({SOURCE_LIST, COMPOSE_BRIEF, CHANNEL_POST, TEAM_WHO_DOES_WHAT, TEAM_TRENDS})


def runtime_free(definition: dict[str, Any]) -> bool:
    nodes = definition.get("nodes") if isinstance(definition, dict) else None
    if not isinstance(nodes, list) or not nodes:
        return False
    for node in nodes:
        kind = str((node or {}).get("type") or "")
        action = str(dict((node or {}).get("config") or {}).get("action") or "")
        if kind not in PLATFORM_NODE_KINDS and not (kind == NODE_PLATFORM_ACTION and action in PLATFORM_ACTIONS):
            return False
    return True


__all__ = ["runtime_free"]
