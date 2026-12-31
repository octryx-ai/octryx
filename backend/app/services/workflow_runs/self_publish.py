"""The closed shape a flow's author may publish alone: actions that only read (Gather, who does what, Compose), a plain
"go on?" confirmation, outcomes that move nothing and Posts to places the author bound. Else four-eyes."""

from __future__ import annotations

from typing import Any

from .platform.catalog import (
    CHANNEL_POST,
    COMPOSE_BRIEF,
    SOURCE_LIST,
    TEAM_TRENDS,
    TEAM_WHO_DOES_WHAT,
    action_class,
)

NODE_KINDS = frozenset({"start", "platform_action", "user_confirmation", "outcome"})
ACTIONS = frozenset({SOURCE_LIST, COMPOSE_BRIEF, TEAM_WHO_DOES_WHAT, TEAM_TRENDS})
CONFIRMATION_SUBJECTS = frozenset({"advance"})
# An outcome with either of these moves a Work item or routes the run on.
OUTCOME_EFFECTS = frozenset({"work_state", "routing"})


def _allowed(node: Any, own_targets: frozenset[str]) -> bool:
    if not isinstance(node, dict) or node.get("type") not in NODE_KINDS:
        return False
    config = dict(node.get("config") or {})
    if node["type"] == "platform_action" and config.get("action") == CHANNEL_POST:
        return str(dict(config.get("params") or {}).get("target") or "") in own_targets
    if node["type"] == "platform_action":
        return config.get("action") in ACTIONS and action_class(config) == "read_only"
    if node["type"] == "user_confirmation":
        return config.get("subject") in CONFIRMATION_SUBJECTS
    if node["type"] == "outcome":
        return not OUTCOME_EFFECTS & set(config)
    return True


def self_publishable(definition: Any, *, own_targets: frozenset[str] = frozenset()) -> bool:
    nodes = definition.get("nodes") if isinstance(definition, dict) else None
    return isinstance(nodes, list) and bool(nodes) and all(_allowed(node, own_targets) for node in nodes)


__all__ = ["ACTIONS", "CONFIRMATION_SUBJECTS", "NODE_KINDS", "OUTCOME_EFFECTS", "self_publishable"]
