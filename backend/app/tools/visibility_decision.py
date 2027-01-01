"""Result of checking a tool against the workspace policy."""

from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True)
class ToolVisibilityDecision:
    tool_name: str
    visible: bool
    reason: str
    owner_type: str
    source: str
    connector: str | None = None
    required_config: str | None = None
    policy: str = "connector_activation"
    evidence: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
