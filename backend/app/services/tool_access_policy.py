"""Project-scoped tool access policy helpers."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from app.tool_contracts.call_metadata import get_tool_call_metadata

from .tool_access_policy_config import project_enforces_read_only_tools, project_restricts_tools
from .tool_access_policy_rules import (
    HIGH_RISK_EXPLICIT_ALLOW_REASON,
    ToolProjectPolicyDecision,
    decide_tool_project_policy,
)


def tool_project_policy_decision(
    tool_name: str,
    project_config: dict[str, Any] | None,
    params: dict[str, Any] | None = None,
) -> ToolProjectPolicyDecision:
    normalized_name = str(tool_name or "").strip()
    metadata = get_tool_call_metadata(normalized_name, params)
    return decide_tool_project_policy(normalized_name, metadata, project_config)


def tool_is_allowed_by_project_policy(tool_name: str, project_config: dict[str, Any] | None) -> bool:
    return tool_project_policy_decision(tool_name, project_config).allowed


def explain_tool_project_policy_denial(tool_name: str, project_config: dict[str, Any] | None) -> str | None:
    decision = tool_project_policy_decision(tool_name, project_config)
    if decision.allowed:
        return None
    return decision.error_message or "Blocked by the project tool policy."


def filter_tool_definitions_for_project_policy(
    tool_definitions: list[dict[str, Any]],
    project_config: dict[str, Any] | None,
    *,
    confirmed_per_call: Callable[[str], bool] | None = None,
    locked_in_read_only: frozenset[str] = frozenset(),
) -> list[dict[str, Any]]:
    # Confirmed-per-call tools answer the high-risk explicit-allow rule exactly as dispatch does, so the offered tools
    # and dispatch agree. ``locked_in_read_only``: never offered in a read-only project, also under visibility rules,
    # which the decision reads before the project's mode.

    if not project_restricts_tools(project_config):
        return tool_definitions
    locked = locked_in_read_only if project_enforces_read_only_tools(project_config) else frozenset()
    filtered: list[dict[str, Any]] = []
    for definition in tool_definitions:
        function = definition.get("function") if isinstance(definition, dict) else None
        tool_name = str((function or {}).get("name") or "").strip() if isinstance(function, dict) else ""
        if tool_name in locked:
            continue
        decision = tool_project_policy_decision(tool_name, project_config)
        if decision.allowed or (
            decision.reason == HIGH_RISK_EXPLICIT_ALLOW_REASON
            and confirmed_per_call is not None
            and confirmed_per_call(tool_name)
        ):
            filtered.append(definition)
    return filtered


def blocked_tool_result(
    tool_name: str,
    decision: ToolProjectPolicyDecision | None = None,
) -> dict[str, Any]:
    resolved_decision = decision or tool_project_policy_decision(tool_name, {})
    return {
        "error": resolved_decision.error_message or "Tool is blocked by the project tool policy",
        "tool_name": str(tool_name or "").strip(),
        "policy": resolved_decision.policy,
        "policy_decision": resolved_decision.to_dict(),
    }


__all__ = [
    "blocked_tool_result",
    "explain_tool_project_policy_denial",
    "filter_tool_definitions_for_project_policy",
    "tool_project_policy_decision",
    "tool_is_allowed_by_project_policy",
]
