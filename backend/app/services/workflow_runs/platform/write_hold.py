"""Which of a run's dispatches an emergency stop holds: every new external write, never a read or a local copy."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.tool_contracts.capability_requirements import (
    CAPABILITY_DELIVER,
    CAPABILITY_READ_ONLY,
    tool_required_capability,
)
from app.tool_contracts.metadata import get_tool_definition_metadata

from ....models import WorkflowRun
from ...data_access.new_work_hold import HELD_CODE, new_work_held

HELD_REASON = "an emergency stop holds new external work in this Workspace; retry after it is lifted"
_EXTERNAL_OWNERS = frozenset({"connector", "mcp", "dynamic_database", "dynamic_rest"})
# Their command decides whether they write; only a read-only step has every command checked to be a read.
_COMMAND_TOOLS = frozenset({"run_cli_command", "start_runtime_process"})


def writes_externally(tool: str, capability_class: str) -> bool:
    required = tool_required_capability(tool)
    if required == CAPABILITY_DELIVER:
        return True
    if tool in _COMMAND_TOOLS:
        return capability_class != CAPABILITY_READ_ONLY
    # A custom REST write an admin declared ``change`` still leaves the platform.
    return required != CAPABILITY_READ_ONLY and get_tool_definition_metadata(tool).owner_type in _EXTERNAL_OWNERS


async def run_writes_held(db: AsyncSession, run: WorkflowRun) -> bool:
    return await new_work_held(db, run.project_id, person_id=run.requested_by)


__all__ = ["HELD_CODE", "HELD_REASON", "run_writes_held", "writes_externally"]
