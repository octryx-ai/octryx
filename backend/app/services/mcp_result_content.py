"""A governed MCP tool's result through the content check before it reaches the client's model."""

from __future__ import annotations

from typing import Any

from .classification_tool_policy import tool_connector_family
from .content_conversation.state import CHAT_CONVERSATION
from .content_fencing.knowledge import fence_knowledge_result
from .content_routing.tool_results import check_tool_result
from .policy_evaluation.schema import ORIGIN_MCP


async def mcp_result_checked(tool_name: str, result: dict[str, Any], workspace_id: Any) -> dict[str, Any]:
    if not isinstance(workspace_id, str):
        return result  # a refusal before any tool ran
    return fence_knowledge_result(tool_name, await _mcp_content_checked(tool_name, result, workspace_id))


async def _mcp_content_checked(tool_name: str, result: dict[str, Any], workspace_id: str) -> dict[str, Any]:
    outcome = await check_tool_result(
        result, tool_name=tool_name, family=tool_connector_family(tool_name), origin=ORIGIN_MCP,
        workspace_id=workspace_id, session_id=None, conversation=CHAT_CONVERSATION,
    )
    if outcome.notice and not outcome.blocked and isinstance(outcome.result, dict):
        return {**outcome.result, "content_policy": dict(outcome.notice)}
    return outcome.result


__all__ = ["mcp_result_checked"]
