"""Governed MCP capability discovery (``list_mcp_server_tools``). Discovery shows exactly what dispatch would admit."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.tool_contracts.context import ToolContext

from .mcp_capability_decisions import (
    McpCapabilityDecision,
    blocked_mcp_capability_discovery_result,
    decide_mcp_capability,
)
from .mcp_capability_gate import McpCapabilityRef, governed_capability_workspace, mcp_capability_approval_subject
from .mcp_governance.capability_policy import load_mcp_capability_index
from .tool_approval.rules import tool_approval_requirement


@dataclass(frozen=True, slots=True)
class McpCapabilityListing:
    visible: tuple[tuple[Any, McpCapabilityDecision, bool], ...] = ()
    blocked_result: dict[str, Any] | None = None
    blocked_reason: str | None = None


async def governed_mcp_capability_listing(
    context: ToolContext,
    *,
    server_name: str,
    tools: list[Any],
) -> McpCapabilityListing:
    # An unverifiable context gets the same named denial dispatch would return, never an empty success.
    workspace = governed_capability_workspace(context, server_name=server_name, tool_name="")
    if isinstance(workspace, McpCapabilityDecision):
        return McpCapabilityListing(
            blocked_result=blocked_mcp_capability_discovery_result(workspace),
            blocked_reason=workspace.reason,
        )
    index = await load_mcp_capability_index(context.db, workspace_id=workspace)
    visible: list[tuple[Any, McpCapabilityDecision, bool]] = []
    for tool in tools:
        decision = decide_mcp_capability(index, server_name=server_name, tool_name=str(getattr(tool, "name", "")))
        if not decision.allowed:
            continue
        subject = mcp_capability_approval_subject(
            McpCapabilityRef(server_name=decision.server_name, tool_name=decision.tool_name, arguments={}),
            decision,
        )
        requirement = tool_approval_requirement(subject.subject_key, context.project_config, subject=subject)
        visible.append((tool, decision, requirement.required))
    return McpCapabilityListing(visible=tuple(visible))


__all__ = ["McpCapabilityListing", "governed_mcp_capability_listing"]
