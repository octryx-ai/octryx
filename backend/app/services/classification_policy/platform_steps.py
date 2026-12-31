"""The platform's steps of the classification version workflow: test cases, approval, cleared models, model levels."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ..data_classification.version_steps import VersionSteps
from ..gateway_contract.alias_listing import gateway_aliases
from ..model_gateway.level_policy import load_level_policy
from ..policy_engine.test_bench import custom_text
from ..policy_engine.test_cases import run_cases
from ..workflow_runs.approvals import decide_pending_approval


async def run_published_cases(db: AsyncSession) -> dict[str, Any]:
    return await run_cases(db, await custom_text(db, None))


PLATFORM_STEPS = VersionSteps(
    run_cases=run_published_cases,
    decide_approval=decide_pending_approval,
    read_policy=load_level_policy,
    read_model_levels=gateway_aliases,
)

__all__ = ["PLATFORM_STEPS"]
