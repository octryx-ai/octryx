"""The Workspace's child-session settings (``children``): how many run at once, how many one session may start, and
the budgets per child. Saved through the audited project-config patch, like the other Workspace rules."""

from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Project
from ..runner_access.eligibility import SWITCH_FORBIDDEN, WORKSPACE_SWITCH
from ..session_contracts.child_limits import (
    DEFAULT_MAX_PARALLEL,
    DEFAULT_MAX_TOTAL,
    MAX_PARALLEL_CEILING,
    POLICY_KEY,
    usd,
)
from ..workspace_config.store import write_config_section
from .rules import ERROR_INVALID, WorkspaceSettingsError, _config

_KEYS = ("max_parallel", "max_total", "default_budget_usd", "max_budget_usd")
# Sanity caps for a typo, not policy: a budget beyond them would also overflow the float it is saved as.
_MAX_TOTAL_CEILING = 10_000
_BUDGET_CEILING_USD = Decimal(1_000_000)


def children_view(project: Project) -> dict[str, Any]:
    config = _config(project)
    section = config.get(POLICY_KEY) if isinstance(config.get(POLICY_KEY), Mapping) else {}
    return {
        "defaults": {"max_parallel": DEFAULT_MAX_PARALLEL, "max_total": DEFAULT_MAX_TOTAL},
        "max_parallel_ceiling": MAX_PARALLEL_CEILING,
        **{key: section.get(key) for key in _KEYS},
        # Children run only on the server runner pool.
        "server_runners_off": config.get(WORKSPACE_SWITCH) == SWITCH_FORBIDDEN,
    }


def _count(value: Any, key: str, low: int, high: int | None) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value < low or (high is not None and value > high):
        bound = f"{low} to {high}" if high is not None else f"at least {low}"
        raise WorkspaceSettingsError(ERROR_INVALID, key, f"a whole number, {bound}")
    return value


def _budget(value: Any, key: str) -> float | None:
    if value is None:
        return None
    amount = usd(value)
    if amount is None or isinstance(value, str) or amount > _BUDGET_CEILING_USD:
        raise WorkspaceSettingsError(ERROR_INVALID, key, f"a positive amount in USD, at most {_BUDGET_CEILING_USD:,}")
    return float(value)


async def save_children(db: AsyncSession, project: Project, body: Any, *, actor_id: str) -> dict[str, Any]:
    if not isinstance(body, Mapping):
        raise WorkspaceSettingsError(ERROR_INVALID, "")
    settings = {
        "max_parallel": _count(body.get("max_parallel"), "max_parallel", 1, MAX_PARALLEL_CEILING),
        "max_total": _count(body.get("max_total"), "max_total", 1, _MAX_TOTAL_CEILING),
        "default_budget_usd": _budget(body.get("default_budget_usd"), "default_budget_usd"),
        "max_budget_usd": _budget(body.get("max_budget_usd"), "max_budget_usd"),
    }
    default, maximum = settings["default_budget_usd"], settings["max_budget_usd"]
    if default is not None and maximum is not None and default > maximum:
        raise WorkspaceSettingsError(ERROR_INVALID, "default_budget_usd", "at most the maximum budget per child")
    # Empty fields are left out: the platform defaults apply, and a budget then exists only per task.
    # ``settings`` is the checked form already; the store has nothing further to normalize.
    await write_config_section(
        db, project=project, key=POLICY_KEY, value={key: value for key, value in settings.items() if value is not None},
        actor_user_id=actor_id, normalize=dict, replace=True)
    await db.flush()
    return children_view(project)


__all__ = ["children_view", "save_children"]
