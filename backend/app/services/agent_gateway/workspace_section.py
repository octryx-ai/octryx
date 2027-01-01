"""The stored ``agent_gateway_policy`` section of a Workspace: its checked form and its one write."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Project
from ..workspace_config.store import write_config_section
from .policy_keys import AGENT_GATEWAY_POLICY_CONFIG_KEY, AgentGatewayPolicyError
from .policy_normalize import normalize_agent_gateway_policy


def normalize_gateway_section(value: Any) -> dict[str, Any]:
    try:
        return normalize_agent_gateway_policy(value)
    except AgentGatewayPolicyError as error:
        raise HTTPException(status_code=400, detail=f"{error.path}: {error.reason}") from None


async def write_gateway_section(
    db: AsyncSession, *, project: Project, section: Mapping[str, Any], actor_id: str, replace: bool = False
) -> None:
    # Audited, never commits; the whole merged policy is checked, not only the keys in ``section``.
    await write_config_section(
        db, project=project, key=AGENT_GATEWAY_POLICY_CONFIG_KEY, value=section, actor_user_id=actor_id,
        normalize=normalize_gateway_section, replace=replace,
    )


__all__ = ["normalize_gateway_section", "write_gateway_section"]
