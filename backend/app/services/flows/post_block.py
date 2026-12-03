"""The editor's Post block: the composed brief to a place bound to the Workspace (``post_targets``), chosen from the
Workspace's places; nothing else to fill in."""

from __future__ import annotations

from typing import Any

from ..workflow_runs.platform.catalog import CHANNEL_POST
from .blocks import BlockField, BlockSpec

TARGETS_OPTIONS = "/api/v1/team-flows/post-targets?workspace_id={workspace_id}"


def _post(values: dict[str, Any]) -> dict[str, Any]:
    return {"type": "platform_action", "label": "Post the brief",
            "config": {"action": CHANNEL_POST, "params": {"target": values["target"]}}}


def _read_post(node: dict[str, Any]) -> dict[str, Any] | None:
    config = dict(node.get("config") or {})
    if node.get("type") != "platform_action" or config.get("action") != CHANNEL_POST:
        return None
    return {"target": dict(config.get("params") or {}).get("target")}


def post_block(composed: str) -> BlockSpec:
    return BlockSpec("post", "Post the brief", (BlockField("target", "Post to", "choice", TARGETS_OPTIONS),), _post,
                     consumes=(composed,), max_count=1, read=_read_post)


__all__ = ["post_block"]
