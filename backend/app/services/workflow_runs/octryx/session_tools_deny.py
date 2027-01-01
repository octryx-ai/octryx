"""The tools a run-bound session's current phase denies, refused on the MCP paths before the tool runs."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ....models import AgentPresence, Session
from ...agent_tools_deny import denied_tool_payload
from ...workflow_run_contracts.session_runs import active_run_for_session
from .contract import run_contract, session_principal
from .contract_phase import phase_denied_tools


async def run_session_denied_tools(db: AsyncSession, session_key: str | None) -> frozenset[str]:
    key = session_key.strip() if isinstance(session_key, str) else ""
    if not key:
        return frozenset()
    presence = (await db.execute(select(AgentPresence).where(AgentPresence.session_key == key))).scalar_one_or_none()
    run = await active_run_for_session(db, presence.session_id) if presence and presence.session_id else None
    session = await db.get(Session, presence.session_id) if run is not None else None
    phase = (await run_contract(db, run, principal=await session_principal(db, session), session=session)).get(
        "phase") if run is not None else None
    return phase_denied_tools(phase, running=run is not None and run.status == "running")


async def run_session_mcp_refusal(db: AsyncSession, session_key: str | None, tool_name: str
                                  ) -> dict[str, Any] | None:
    if tool_name not in await run_session_denied_tools(db, session_key):
        return None
    return denied_tool_payload(tool_name)


__all__ = ["run_session_denied_tools", "run_session_mcp_refusal"]
