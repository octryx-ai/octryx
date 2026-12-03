"""The blocks every Workspace has: read from a source, write a brief, ask before going on, post the brief."""

from __future__ import annotations

from typing import Any

from ..workflow_runs.platform.catalog import COMPOSE_BRIEF, SOURCE_LIST, TEAM_TRENDS, TEAM_WHO_DOES_WHAT
from ..workflow_runs.sources.contract import SourceContractError, is_known_source, source_query
from .blocks import BlockField, BlockSpec, register_block
from .post_block import post_block

SOURCES_OPTIONS = "/api/v1/team-flows/sources?workspace_id={workspace_id}"
GATHERED, COMPOSED, TRENDS = "gathered_items", "composed_brief", "team_trends"
MAX_GATHERS = 8


def _gather_check(values: dict[str, Any]) -> str | None:
    if not is_known_source(values["source"]):
        return f"no source named '{values['source']}' is connected to this Workspace."
    try:
        source_query(values["source"], values["query"])
    except SourceContractError as error:
        return f"the query: {error}"
    return None


def _gather(values: dict[str, Any]) -> dict[str, Any]:
    return {"type": "platform_action", "label": (values.get("title") or values["source"])[:120],
            "config": {"action": SOURCE_LIST, "params": {"source": values["source"], "query": values["query"]}}}


def _compose(values: dict[str, Any]) -> dict[str, Any]:
    return {"type": "platform_action", "label": "Write the brief",
            "config": {"action": COMPOSE_BRIEF, "params": {"instruction": values["instruction"]}}}


def _approval(values: dict[str, Any]) -> dict[str, Any]:
    return {"type": "user_confirmation", "label": (values.get("question") or "Use this brief?")[:120],
            "config": {"subject": "advance", "shows": COMPOSED}}


def _action(node: dict[str, Any], action: str) -> dict[str, Any] | None:
    config = dict(node.get("config") or {})
    return dict(config.get("params") or {}) if node.get("type") == "platform_action" and config.get(
        "action") == action else None


def _read_gather(node: dict[str, Any]) -> dict[str, Any] | None:
    params = _action(node, SOURCE_LIST)
    return None if params is None else {"source": params.get("source"), "title": node.get("label"),
                                        "query": params.get("query") or {}}


def _read_compose(node: dict[str, Any]) -> dict[str, Any] | None:
    params = _action(node, COMPOSE_BRIEF)
    return None if params is None else {"instruction": params.get("instruction")}


def _read_approval(node: dict[str, Any]) -> dict[str, Any] | None:
    shows = dict(node.get("config") or {}).get("shows")
    return {"question": node.get("label")} if node.get("type") == "user_confirmation" and shows == COMPOSED else None


def _team(_values: dict[str, Any]) -> dict[str, Any]:
    return {"type": "platform_action", "label": "Who does what", "config": {"action": TEAM_WHO_DOES_WHAT, "params": {}}}


def _read_team(node: dict[str, Any]) -> dict[str, Any] | None:
    return {} if _action(node, TEAM_WHO_DOES_WHAT) is not None else None


def _trends(_values: dict[str, Any]) -> dict[str, Any]:
    return {"type": "platform_action", "label": "Team trends", "config": {"action": TEAM_TRENDS, "params": {}}}


def _read_trends(node: dict[str, Any]) -> dict[str, Any] | None:
    return {} if _action(node, TEAM_TRENDS) is not None else None


def register_builtin_blocks() -> None:
    register_block(BlockSpec(
        "gather", "Read from a source",
        (BlockField("source", "Source", "choice", SOURCES_OPTIONS), BlockField("title", "Name", "text", required=False),
         BlockField("query", "What to read", "query", required=False)),
        _gather, produces=(GATHERED,), max_count=MAX_GATHERS, check=_gather_check, read=_read_gather))
    register_block(BlockSpec("compose", "Write a brief", (BlockField("instruction", "What to write", "text"),),
                             _compose, consumes_any=(GATHERED, TRENDS), produces=(COMPOSED,), max_count=1,
                             read=_read_compose))
    register_block(BlockSpec("approval", "Ask before going on",
                             (BlockField("question", "Question", "text", required=False),),
                             _approval, consumes=(COMPOSED,), max_count=1, read=_read_approval))
    register_block(BlockSpec("who_does_what", "Who does what", (), _team, consumes=(GATHERED,), max_count=1,
                             read=_read_team))
    register_block(BlockSpec("team_trends", "Team trends", (), _trends, produces=(TRENDS,), max_count=1,
                             read=_read_trends))
    register_block(post_block(COMPOSED))


__all__ = ["register_builtin_blocks"]
