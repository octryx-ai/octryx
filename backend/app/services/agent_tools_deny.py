"""An agent's ``tools_deny`` at dispatch, on every path. It narrows what runs, never only what the model sees."""

from __future__ import annotations

from typing import Any

from app.tool_contracts.results import annotate_tool_result_payload

REASON_AGENT_TOOLS_DENY = "agent_tools_deny"
REFUSAL_POLICY = "agent_tools_deny"


def denied_tools(agent_definition: dict[str, Any] | None) -> frozenset[str]:
    return frozenset(str(item) for item in (agent_definition or {}).get("toolsDeny") or [] if str(item).strip())


def denied_tool_payload(tool_name: str) -> dict[str, Any]:
    return {"error": f"Tool '{tool_name}' was not run: the agent's published tools deny excludes it.",
            "status": "denied", "tool_name": tool_name, "reason": REASON_AGENT_TOOLS_DENY}


def agent_tools_deny_refusal(tool_name: str, context: Any) -> dict[str, Any] | None:
    if tool_name not in denied_tools(getattr(context, "agent_definition", None)):
        return None
    return annotate_tool_result_payload(tool_name, denied_tool_payload(tool_name), category="denied_by_policy",
                                        reason=REASON_AGENT_TOOLS_DENY, policy=REFUSAL_POLICY)


__all__ = ["REASON_AGENT_TOOLS_DENY", "agent_tools_deny_refusal", "denied_tool_payload", "denied_tools"]
