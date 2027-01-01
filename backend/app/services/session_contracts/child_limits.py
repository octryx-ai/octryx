"""How many child sessions a parent may run at once, how deep they nest, and what one task carries."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

CHILD_TOOL = "start_child_sessions"
STATUS_TOOL = "child_sessions_status"
CANCEL_TOOL = "cancel_child_sessions"
READ_ONLY_MODE = "plan"
BYPASS_MODE = "bypassPermissions"
ORIGIN_CHILD = "sub_agent"
TRIGGER_CHILD = "child_session"
CHILD_TASK_KEY = "child_task"
STATE_RUNNING = "running"
STATE_STARTING = "starting"
STATE_NEEDS_CONFIGURATION = "needs_configuration"
STATE_QUEUED = "queued"
STATE_FINISHED = "finished"
STATE_FAILED = "failed"
STATE_REFUSED = "refused"
STATE_CANCELLED = "cancelled"
MAX_DEPTH = 1
MAX_TASKS_PER_CALL = 8
MAX_TITLE_CHARS = 120
MAX_PROMPT_CHARS = 8000
MAX_PATH_PATTERNS = 20
MAX_PATH_PATTERN_CHARS = 200
POLICY_KEY = "children"
DEFAULT_MAX_PARALLEL = 3
MAX_PARALLEL_CEILING = 10
DEFAULT_MAX_TOTAL = 24


def _section(project_config: Any) -> Any:
    return project_config.get(POLICY_KEY) if isinstance(project_config, dict) else None


def max_parallel(project_config: Any) -> int | None:
    section = _section(project_config)
    if section is None:
        return DEFAULT_MAX_PARALLEL
    raw = section.get("max_parallel", DEFAULT_MAX_PARALLEL) if isinstance(section, dict) else None
    if isinstance(raw, bool) or not isinstance(raw, int) or not 1 <= raw <= MAX_PARALLEL_CEILING:
        return None
    return raw


def max_total(project_config: Any) -> int | None:
    section = _section(project_config)
    if section is None:
        return DEFAULT_MAX_TOTAL
    raw = section.get("max_total", DEFAULT_MAX_TOTAL) if isinstance(section, dict) else None
    return raw if isinstance(raw, int) and not isinstance(raw, bool) and raw >= 1 else None


def usd(raw: Any) -> Decimal | None:
    if isinstance(raw, bool) or not isinstance(raw, int | float | str):
        return None
    try:
        value = Decimal(str(raw))
    except InvalidOperation:
        return None
    return value if value.is_finite() and value > 0 else None


def budget_bounds(project_config: Any) -> tuple[Decimal | None, Decimal | None] | None:
    section = _section(project_config)
    if section is None:
        return None, None
    if not isinstance(section, dict):
        return None
    bounds = []
    for key in ("default_budget_usd", "max_budget_usd"):
        raw = section.get(key)
        if raw is not None and usd(raw) is None:
            return None
        bounds.append(usd(raw) if raw is not None else None)
    return bounds[0], bounds[1]


__all__ = [
    "BYPASS_MODE",
    "CANCEL_TOOL",
    "CHILD_TASK_KEY",
    "CHILD_TOOL",
    "DEFAULT_MAX_PARALLEL",
    "DEFAULT_MAX_TOTAL",
    "MAX_DEPTH",
    "MAX_PARALLEL_CEILING",
    "MAX_PATH_PATTERNS",
    "MAX_PATH_PATTERN_CHARS",
    "MAX_PROMPT_CHARS",
    "MAX_TASKS_PER_CALL",
    "MAX_TITLE_CHARS",
    "ORIGIN_CHILD",
    "POLICY_KEY",
    "READ_ONLY_MODE",
    "STATE_CANCELLED",
    "STATE_FAILED",
    "STATE_FINISHED",
    "STATE_NEEDS_CONFIGURATION",
    "STATE_QUEUED",
    "STATE_REFUSED",
    "STATE_RUNNING",
    "STATE_STARTING",
    "STATUS_TOOL",
    "TRIGGER_CHILD",
    "budget_bounds",
    "max_parallel",
    "max_total",
    "usd",
]
