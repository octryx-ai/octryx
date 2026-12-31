"""The classification level's own rule for a tool: connector access and log reads, before any Cedar policy."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ..data_policy_contract import DATA_POLICY_CONFIG_KEY, declared_classification
from .levels import level_registry
from .policy_rules import ACCESS_NONE, ACCESS_READ, CONNECTOR_FAMILIES
from .tool_facts import tool_connector_family, tool_reads_logs, tool_writes
from .workspace_overrides import workspace_level_rules

REASON_CONNECTOR_DENIED = "classification_connector_denied"
REASON_CONNECTOR_READ_ONLY = "classification_connector_read_only"
REASON_LOG_MASKING_NOT_AVAILABLE = "log_masking_not_available"
REASON_ALLOWED = "classification_policy_allows"
REASON_CEDAR_POLICY_DENIED = "cedar_policy_denied"  # = policy_engine.shadow.REASON_CEDAR_POLICY_DENIED

_MESSAGES = {
    REASON_CONNECTOR_DENIED: "The Workspace's data classification does not allow the {family} connector.",
    REASON_CONNECTOR_READ_ONLY: "The Workspace's data classification allows the {family} connector read-only.",
    REASON_LOG_MASKING_NOT_AVAILABLE: (
        "The Workspace's data classification requires masking of sensitive data in logs, which is not available for "
        "log reads yet."
    ),
}


@dataclass(frozen=True, slots=True)
class ToolClassificationDecision:
    allowed: bool
    reason: str
    family: str | None = None
    level: str | None = None
    # Set when the Cedar policy engine (enforce mode) denies: the deciding policies and the log record.
    policy_ids: tuple[str, ...] = ()
    decision_id: str | None = None

    @property
    def message(self) -> str:
        if self.reason == REASON_CEDAR_POLICY_DENIED:
            policies = ", ".join(self.policy_ids) or "evaluation error"
            reference = f" Decision {self.decision_id}." if self.decision_id else ""
            return f"An Octryx policy denies this tool ({policies}).{reference}"
        return _MESSAGES.get(self.reason, "").format(family=self.family or "")

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {"allowed": self.allowed, "reason": self.reason, "family": self.family,
                                   "level": self.level}
        if self.reason == REASON_CEDAR_POLICY_DENIED:
            payload.update(policy_ids=list(self.policy_ids), decision_id=self.decision_id)
        return payload


def builtin_tool_decision(
    name: str, section: Any, params: Mapping[str, Any] | None
) -> ToolClassificationDecision:
    if not isinstance(section, Mapping) or not section.get("level"):
        return ToolClassificationDecision(True, REASON_ALLOWED)
    level = str(section["level"])
    if section.get("log_masking_required") is True and tool_reads_logs(name, params):
        return ToolClassificationDecision(False, REASON_LOG_MASKING_NOT_AVAILABLE, tool_connector_family(name), level)
    family = tool_connector_family(name)
    if family is None:
        return ToolClassificationDecision(True, REASON_ALLOWED, None, level)
    access = (section.get("connectors") or {}).get(family)
    if access == ACCESS_NONE:
        return ToolClassificationDecision(False, REASON_CONNECTOR_DENIED, family, level)
    if access == ACCESS_READ and tool_writes(name, params):
        return ToolClassificationDecision(False, REASON_CONNECTOR_READ_ONLY, family, level)
    return ToolClassificationDecision(True, REASON_ALLOWED, family, level)


async def tool_access_section(db: AsyncSession, stored_config: Any, *, project_id: str | None = None) -> dict[str, Any]:
    section = stored_config.get(DATA_POLICY_CONFIG_KEY) if isinstance(stored_config, Mapping) else None
    level = declared_classification(section)
    if level_registry().get(level) is None:  # none declared, or a level the instance does not know
        return {"level": None}
    # The level's rules met with the Workspace's stricter overrides.
    rules = await workspace_level_rules(db, stored_config, level)
    return {
        "level": level,
        "workspace_id": project_id,
        "connectors": {family: rules.connector_access(family) for family in CONNECTOR_FAMILIES},
        "log_masking_required": rules.log_masking_required,
    }


__all__ = [
    "REASON_ALLOWED",
    "REASON_CEDAR_POLICY_DENIED",
    "REASON_CONNECTOR_DENIED",
    "REASON_CONNECTOR_READ_ONLY",
    "REASON_LOG_MASKING_NOT_AVAILABLE",
    "ToolClassificationDecision",
    "builtin_tool_decision",
    "tool_access_section",
]
