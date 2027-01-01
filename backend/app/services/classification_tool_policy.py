"""The classification policy matrix at the tool admission: connector families and log reads. One decision, called by
every admission point of the chat and the MCP server."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from .data_classification.tool_access import (
    REASON_CEDAR_POLICY_DENIED,
    REASON_CONNECTOR_DENIED,
    REASON_CONNECTOR_READ_ONLY,
    REASON_LOG_MASKING_NOT_AVAILABLE,
    ToolClassificationDecision,
    builtin_tool_decision,
    tool_access_section,
)
from .data_classification.tool_facts import tool_connector_family

CLASSIFICATION_TOOL_POLICY_KEY = "classification_tool_policy"
POLICY_NAME = "classification_policy"


def _shadow_key(name: str, section: Any, params: Mapping[str, Any] | None) -> tuple | None:
    # Only listings are memoized; calls are evaluated every time.
    if params is not None:
        return None
    from .policy_evaluation.request_principal import principal_memo_key

    principal = principal_memo_key()  # Who-conditions make a listing decision per principal
    if not isinstance(section, Mapping) or not section.get("level"):
        return (name, None, principal)
    connectors = section.get("connectors") or {}
    return (name, str(section["level"]), str(section.get("workspace_id") or ""),
            tuple(sorted((str(key), str(value)) for key, value in connectors.items())),
            section.get("log_masking_required") is True, principal)


def classification_tool_decision(
    tool_name: str, project_config: Mapping[str, Any] | None, params: Mapping[str, Any] | None = None
) -> ToolClassificationDecision:
    # In shadow mode Cedar never changes this decision; in enforce mode a Cedar denial hides and refuses the tool.
    name = str(tool_name or "").strip()
    section = (project_config or {}).get(CLASSIFICATION_TOOL_POLICY_KEY) if project_config else None
    decision = builtin_tool_decision(name, section, params)
    from .named_connections.route_planner import planned_connection_ids
    from .policy_evaluation.shadow import LegacyDecision, enforced_denial, shadow_decision
    from .policy_evaluation.tool_admission import POINT_TOOL_ADMISSION, tool_query

    # A call's Cedar context names the connections it will run on; a listing names none.
    base = dict(project_config) if project_config else None
    connections = planned_connection_ids(name, dict(params), base) if params is not None else ()
    comparison = shadow_decision(
        POINT_TOOL_ADMISSION,
        LegacyDecision(decision.allowed, decision.reason),
        lambda: tool_query(name, section if isinstance(section, Mapping) else None, params, connections=connections),
        memo_key=_shadow_key(name, section, params),
    )
    denial = enforced_denial(decision.allowed, comparison)
    if denial is not None:
        return ToolClassificationDecision(False, REASON_CEDAR_POLICY_DENIED, decision.family, decision.level,
                                          denial.policy_ids, denial.decision_id)
    return decision


def classification_tool_refusal(
    tool_name: str, project_config: Mapping[str, Any] | None, params: Mapping[str, Any] | None
) -> dict[str, Any] | None:
    decision = classification_tool_decision(tool_name, project_config, params)
    if decision.allowed:
        return None
    return {
        "error": decision.message,
        "tool_name": str(tool_name or "").strip(),
        "policy": POLICY_NAME,
        "reason": decision.reason,
        "policy_decision": decision.to_dict(),
    }


async def classification_tool_policy_section(
    db: AsyncSession, stored_config: Any, *, project_id: str | None = None
) -> dict[str, Any]:
    from .policy_evaluation.runtime import maintain_policy_runtime

    await maintain_policy_runtime()
    return await tool_access_section(db, stored_config, project_id=project_id)


__all__ = [
    "CLASSIFICATION_TOOL_POLICY_KEY",
    "POLICY_NAME",
    "REASON_CONNECTOR_DENIED",
    "REASON_CONNECTOR_READ_ONLY",
    "REASON_LOG_MASKING_NOT_AVAILABLE",
    "ToolClassificationDecision",
    "classification_tool_decision",
    "classification_tool_policy_section",
    "classification_tool_refusal",
    "builtin_tool_decision",
    "tool_connector_family",
]
