"""The platform Assistant answers every turn that names no agent. A missing or inactive Assistant refuses the turn
explicitly, never a silent run without an agent."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import AgentDefinition
from ..platform_agent_contracts.identity import ASSISTANT, PLATFORM_AGENT_KEYS
from ..session_contracts.turn_refusals import TurnRefusalState, TurnRefusedError


async def platform_default_agent_id(db: AsyncSession) -> str:
    row = (await db.execute(
        select(AgentDefinition).where(AgentDefinition.builtin_key == ASSISTANT))).scalar_one_or_none()
    if row is None or not row.is_active:
        reason = "agent_missing" if row is None else "agent_inactive"
        raise TurnRefusedError(TurnRefusalState.AGENT_DEFINITION_REFUSED,
                               f"The platform Assistant cannot run ({reason}); an admin must restore it.")
    return row.id


async def is_platform_agent_id(db: AsyncSession, agent_id: str) -> bool:
    if not agent_id:
        return False
    key = (await db.execute(select(AgentDefinition.builtin_key).where(AgentDefinition.id == agent_id))).scalar()
    return str(key or "") in PLATFORM_AGENT_KEYS

