"""What a flow's steps hand on: Gather produces gathered items, Team trends the month's trends; Compose writes from
either and produces a brief, which an approval step may show (``shows: composed_brief``) and Post sends."""

from __future__ import annotations

from typing import Any

from ..platform.catalog import CHANNEL_POST, COMPOSE_BRIEF, SOURCE_LIST, TEAM_TRENDS, TEAM_WHO_DOES_WHAT

GATHERED_ITEMS = "gathered_items"
COMPOSED_BRIEF = "composed_brief"
# What a brief can be written from: read items, the team trends, or both (the check needs one set, not "any of").
BRIEF_INPUT = "items_or_team_trends"


def flow_produces(kind: str, config: dict[str, Any]) -> set[str]:
    action = str(config.get("action") or "") if kind == "platform_action" else ""
    return {SOURCE_LIST: {GATHERED_ITEMS, BRIEF_INPUT}, TEAM_TRENDS: {BRIEF_INPUT},
            COMPOSE_BRIEF: {COMPOSED_BRIEF}}.get(action, set())


def flow_consumes(kind: str, config: dict[str, Any]) -> set[str]:
    action = str(config.get("action") or "") if kind == "platform_action" else ""
    return {COMPOSE_BRIEF: {BRIEF_INPUT}, CHANNEL_POST: {COMPOSED_BRIEF},
            TEAM_WHO_DOES_WHAT: {GATHERED_ITEMS}}.get(action, set())


__all__ = ["BRIEF_INPUT", "COMPOSED_BRIEF", "GATHERED_ITEMS", "flow_consumes", "flow_produces"]
