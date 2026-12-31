"""The capability class a schedule (a scheduler ``Task``) declares."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from fastapi import HTTPException

from .declared import (
    DECLARED_CAPABILITY_KEY,
    DECLARED_RUN_CAPABILITY_METADATA_KEY,
    SOURCE_SCHEDULE_DEFINITION,
    DeclaredRunCapability,
    declared_run_capability,
    validate_declared_capability_class,
)


def _config(config: Any) -> dict[str, Any]:
    return config if isinstance(config, dict) else {}


def schedule_declared_capability(task: Any) -> DeclaredRunCapability:
    return declared_run_capability(
        _config(getattr(task, "config", None)).get(DECLARED_CAPABILITY_KEY), source=SOURCE_SCHEDULE_DEFINITION
    )


def schedule_session_capability_metadata(task: Any) -> dict[str, Any]:
    return {DECLARED_RUN_CAPABILITY_METADATA_KEY: schedule_declared_capability(task).to_metadata()}


def schedule_tool_context_capability(task: Any) -> dict[str, Any]:
    return schedule_declared_capability(task).tool_context_state()


def schedule_step_tool_names(steps: Iterable[Any]) -> list[str]:
    names: list[str] = []
    for step in steps:
        action = str(getattr(step, "connector_action", None) or "").strip()
        if action:
            names.append(action)
        names.extend(str(item).strip() for item in getattr(step, "allowed_tools", None) or [] if str(item).strip())
    return sorted(set(names))


def _step_connector_calls(steps: Iterable[Any]) -> list[tuple[str, dict[str, Any]]]:
    # The stored arguments, before templates resolve: a ``{{...}}`` value is judged as the text it is stored as.
    return [
        (str(getattr(step, "connector_action", None) or "").strip(), _config(getattr(step, "connector_params", None)))
        for step in steps
    ]


def require_valid_schedule_capability(config: Any, steps: Iterable[Any] = ()) -> None:
    stored_steps = list(steps)
    errors = validate_declared_capability_class(
        _config(config).get(DECLARED_CAPABILITY_KEY), tool_names=schedule_step_tool_names(stored_steps),
        tool_calls=_step_connector_calls(stored_steps), subject="Task",
    )
    if errors:
        raise HTTPException(status_code=422, detail={"valid": False, "errors": errors})


__all__ = [
    "require_valid_schedule_capability",
    "schedule_declared_capability",
    "schedule_session_capability_metadata",
    "schedule_step_tool_names",
    "schedule_tool_context_capability",
]
