"""Flows for teams: Gather reads a source through the contract, Compose writes one brief from what was gathered, Post
sends it to a place bound to the Workspace."""

from __future__ import annotations

from app.connector_registry import provider_paths

__path__ = [*__path__, *provider_paths(__name__)]

from ..platform.catalog import CHANNEL_POST, COMPOSE_BRIEF, SOURCE_LIST, TEAM_TRENDS, TEAM_WHO_DOES_WHAT
from .builtin import register_builtin_sources
from .compose import compose as compose_brief
from .gather import gather as gather_items
from .post import post as post_brief
from .team_trends_block import team_trends
from .team_view import who_does_what

FLOW_ACTIONS = {SOURCE_LIST: gather_items, COMPOSE_BRIEF: compose_brief, CHANNEL_POST: post_brief,
                TEAM_WHO_DOES_WHAT: who_does_what, TEAM_TRENDS: team_trends}
register_builtin_sources()

__all__ = ["FLOW_ACTIONS"]
