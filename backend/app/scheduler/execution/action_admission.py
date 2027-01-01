"""Admission of an Action's general agent turn before any session or model dispatch."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.services.agent_definition_execution_states import REFUSAL_STATUSES, STATUS_RESOLVED

from ...services.action_run_contracts.admission import (
    AGENT_AND_WORKFLOW,
    AGENT_ID_INVALID,
    AGENT_NOT_FOUND,
    AGENT_TURN_TASK_TYPES,
    AGENT_WORKSPACE_MISMATCH,
    CONFIG_INVALID,
    INSTRUCTION_MISSING,
    PROMPT_INVALID,
    TYPE_UNSUPPORTED,
    ActionAdmissionError,
)
from ...services.agent_definition_execution import resolve_agent_definition_for_execution
from ...services.agent_definition_execution_outcomes import AgentDefinitionExecutionError


@dataclass(frozen=True)
class AdmittedAgentTurn:
    prompt: str
    agent_definition: dict[str, Any] | None
    runtime_target_id: str | None
    thinking_level: Any


def _optional_text(value: Any, code: str) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ActionAdmissionError(code)
    return value.strip()


def _nonblank(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def has_authored_instruction(payload: dict[str, Any]) -> bool:
    if any(_nonblank(payload.get(key)) for key in ("goal", "systemPrompt", "outputPrompt")):
        return True
    return any(
        isinstance(step, dict) and step.get("isEnabled") and _nonblank(step.get("instructions"))
        for step in payload.get("steps") or []
    )


async def admit_agent_turn(db: AsyncSession, task: Any) -> AdmittedAgentTurn:
    if task.task_type not in AGENT_TURN_TASK_TYPES:
        raise ActionAdmissionError(TYPE_UNSUPPORTED)
    config = task.config if task.config is not None else {}
    if not isinstance(config, dict):
        raise ActionAdmissionError(CONFIG_INVALID)
    agent_definition_id = _optional_text(config.get("agent_definition_id"), AGENT_ID_INVALID)
    if agent_definition_id and config.get("workflow_run"):
        raise ActionAdmissionError(AGENT_AND_WORKFLOW)
    # Checked stripped; executed as configured (unchanged text for known healthy prompt runs).
    prompt = config.get("prompt") if _optional_text(config.get("prompt"), PROMPT_INVALID) else ""
    thinking_level = config.get("thinking_level")

    if not agent_definition_id:
        if not prompt:
            raise ActionAdmissionError(INSTRUCTION_MISSING)
        return AdmittedAgentTurn(prompt=prompt, agent_definition=None, runtime_target_id=None,
                                 thinking_level=thinking_level)

    resolution = await resolve_agent_definition_for_execution(
        db, definition_id=agent_definition_id, visible_to_user_id=task.owner_id
    )
    if resolution.status in REFUSAL_STATUSES:
        # Inactive, not published or mode not configured: the existing typed refusal.
        raise AgentDefinitionExecutionError(resolution)
    payload = resolution.payload
    if resolution.status != STATUS_RESOLVED or not isinstance(payload, dict):
        raise ActionAdmissionError(AGENT_NOT_FOUND)
    target_workspace = str(payload.get("projectId") or "").strip()
    if target_workspace and target_workspace != str(task.project_id or "").strip():
        raise ActionAdmissionError(AGENT_WORKSPACE_MISMATCH)
    if not prompt:
        if not has_authored_instruction(payload) or not _nonblank(payload.get("prompt")):
            raise ActionAdmissionError(INSTRUCTION_MISSING)
        prompt = payload["prompt"]
    return AdmittedAgentTurn(
        prompt=prompt,
        agent_definition=payload,
        runtime_target_id=resolution.runtime_target_id or None,
        thinking_level=resolution.thinking_level or thinking_level,
    )


__all__ = [
    "AGENT_TURN_TASK_TYPES",
    "ActionAdmissionError",
    "AdmittedAgentTurn",
    "admit_agent_turn",
    "has_authored_instruction",
]
