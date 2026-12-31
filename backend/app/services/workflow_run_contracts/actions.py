"""Host-provided actions for a workflow. The engine owns outcomes and routing."""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Protocol

from app.tool_contracts.context import ToolContext
from app.tool_contracts.session_run_tools import SessionRunTools

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

    from app.models import WorkflowRun

SUCCEEDED = "succeeded"
FAILED = "failed"
APPROVAL_PENDING = "approval_pending"


@dataclass(slots=True)
class ToolOutcome:
    state: str
    result: dict[str, Any] = field(default_factory=dict)
    reason: str = ""
    approval_id: str | None = None
    failure_class: str = ""

    @property
    def ok(self) -> bool:
        return self.state == SUCCEEDED


class ToolExecutor(Protocol):
    async def execute_tool_with_plugins(self, tool_name: str, params: dict, context: ToolContext) -> dict: ...


class ToolGovernance(Protocol):
    async def run_governed_tool_checks(self, tool_name: str, params: dict, context: ToolContext) -> dict | None: ...

    # Check visibility without recording a denied tool call. Dispatch still checks the actual arguments.
    def is_tool_visible(self, tool_name: str, project_config: dict[str, Any] | None) -> bool: ...


ActionHandler = Callable[["AsyncSession", "WorkflowRun", dict[str, Any]], Awaitable[ToolOutcome]]


@dataclass(frozen=True, slots=True)
class WorkflowActions:
    tools: ToolExecutor
    governance: ToolGovernance
    handlers: Mapping[str, ActionHandler]
    #: For the tool context of a step whose tool is configured (``ToolContext.run_tools``).
    run_tools: SessionRunTools
