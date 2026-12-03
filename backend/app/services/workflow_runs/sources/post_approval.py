"""Items from outside the company never reach a Post unseen: every path from an external Gather to a channel.post
passes a confirmation that showed the brief it posts and let it on; a rule of every definition, admin-published too."""

from __future__ import annotations

from typing import Any

from ..graph import NODE_APPROVAL, NODE_CONFIRMATION, NODE_PLATFORM_ACTION
from ..platform.catalog import CHANNEL_POST, COMPOSE_BRIEF, SOURCE_LIST
from .contract import source_is_external
from .data_flow import COMPOSED_BRIEF

POST_NEEDS_APPROVAL = "flow_post_needs_approval"
# The routes on which a person let the brief on; any other route of the same box (changed, stopped) does not.
_LET_ON = frozenset({"confirmed", "approved"})


def _action(node: Any) -> str:
    return str(node.config.get("action") or "") if node.kind == NODE_PLATFORM_ACTION else ""


def _external_gathers(graph: Any) -> list[str]:
    return sorted(node.id for node in graph.nodes.values() if _action(node) == SOURCE_LIST and source_is_external(
        str(dict(node.config.get("params") or {}).get("source") or "").strip()))


def _before(graph: Any, node_id: str) -> set[str]:
    seen, frontier = set(), [node_id]
    while frontier:
        current = frontier.pop()
        for edge in graph.edges:
            if edge.target == current and edge.source not in seen:
                seen.add(edge.source)
                frontier.append(edge.source)
    return seen


def _shows_brief(graph: Any, post: Any) -> set[str]:
    # Only a person who saw the brief this Post sends lets it on: a confirmation showing the composed brief, after
    # the Compose the Post reads (``from``, else any Compose).
    named = str(dict(post.config.get("params") or {}).get("from") or "")
    composes = {named} if named else {node.id for node in graph.nodes.values() if _action(node) == COMPOSE_BRIEF}
    return {node.id for node in graph.nodes.values()
            if node.kind in (NODE_CONFIRMATION, NODE_APPROVAL) and node.config.get("shows") == COMPOSED_BRIEF
            and composes & _before(graph, node.id)}


def _unseen_reach(graph: Any, origin: str, holds: set[str]) -> set[str]:
    seen, frontier = {origin}, [origin]
    while frontier:
        node = graph.nodes.get(frontier.pop())
        if node is None:
            continue
        for edge in graph.exits(node.id):
            if (node.id in holds and edge.when in _LET_ON) or edge.target in seen:
                continue
            seen.add(edge.target)
            frontier.append(edge.target)
    return seen


def unseen_posts(graph: Any, gathers: list[str]) -> set[str]:
    unseen: set[str] = set()
    for post in (node for node in graph.nodes.values() if _action(node) == CHANNEL_POST):
        holds = _shows_brief(graph, post)
        if any(post.id in _unseen_reach(graph, gather, holds) for gather in gathers):
            unseen.add(post.id)
    return unseen


def post_approval_errors(graph: Any) -> list[dict[str, str]]:
    unseen = unseen_posts(graph, _external_gathers(graph))
    return [{"code": POST_NEEDS_APPROVAL, "node_id": post,
             "message": f"Post step '{post}' can send items from outside the company that nobody has seen: put an "
                        "approval step that shows the brief (“Use this brief?”) between the Compose and the Post."}
            for post in sorted(unseen)]


__all__ = ["POST_NEEDS_APPROVAL", "post_approval_errors", "unseen_posts"]
