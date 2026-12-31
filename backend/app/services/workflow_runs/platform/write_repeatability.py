"""Which of a run's tool calls may be sent again, and which of them an emergency stop holds."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.tool_contracts.metadata import get_tool_definition_metadata

from ...tool_repeatability import ONCE, READ, REPEATABLE, UNKNOWN, call_repeatability
from .write_hold import writes_externally

SENT_ONCE = frozenset({ONCE, UNKNOWN})


async def repeatability(db: AsyncSession, project_id: str | None, tool: str, arguments: dict[str, Any],
                        capability_class: str) -> str:
    return await call_repeatability(db, tool, arguments, workspace_id=project_id, capability_class=capability_class)


async def may_write_externally(db: AsyncSession, project_id: str | None, tool: str, arguments: dict[str, Any],
                               capability_class: str) -> bool:
    # Resolved first: a REST or MCP tool whose metadata was never loaded looks like a read.
    known = await repeatability(db, project_id, tool, arguments, capability_class)
    if known == UNKNOWN or writes_externally(tool, capability_class):
        return True
    meta = get_tool_definition_metadata(tool)
    return known != READ and (meta.execution_effect == "command" or meta.owner_type == "mcp")


__all__ = ["ONCE", "READ", "REPEATABLE", "SENT_ONCE", "UNKNOWN", "may_write_externally", "repeatability"]
