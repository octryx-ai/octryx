"""The typed refusals of an Action's agent turn, raised before any session or model dispatch."""

from __future__ import annotations

AGENT_TURN_TASK_TYPES = frozenset({"agent_run"})

TYPE_UNSUPPORTED = "action_type_unsupported"
CONFIG_INVALID = "action_config_invalid"
AGENT_ID_INVALID = "action_agent_id_invalid"
PROMPT_INVALID = "action_prompt_invalid"
AGENT_NOT_FOUND = "action_agent_not_found"
AGENT_WORKSPACE_MISMATCH = "action_agent_workspace_mismatch"
INSTRUCTION_MISSING = "action_instruction_missing"
AGENT_AND_WORKFLOW = "action_agent_and_workflow"  # either a workflow run or an agent + prompt

REFUSAL_MESSAGES = {
    TYPE_UNSUPPORTED: "This Action type does not run an agent turn.",
    CONFIG_INVALID: "The Action configuration is not an object.",
    AGENT_ID_INVALID: "The configured agent reference is not a text value.",
    PROMPT_INVALID: "The configured instruction is not a text value.",
    AGENT_NOT_FOUND: "The configured agent is not available to the Action's owner.",
    AGENT_WORKSPACE_MISMATCH: "The configured agent belongs to a different Workspace than the Action.",
    INSTRUCTION_MISSING: "The Action has no instruction and its agent has no authored instruction.",
    AGENT_AND_WORKFLOW: "An Action runs either a workflow run or an agent with a prompt, never both.",
}


class ActionAdmissionError(RuntimeError):
    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)

    def as_metadata(self) -> dict[str, str]:
        return {"code": self.code, "message": REFUSAL_MESSAGES[self.code]}


class WorkflowPhasePreparationError(ActionAdmissionError):
    def __init__(self, code: str, *, reason: str | None = None) -> None:
        super().__init__(code)
        self.reason = reason

    def as_metadata(self) -> dict[str, str]:
        result = {"code": self.code, "message": "The Action's workflow phase could not prepare its turn."}
        if self.reason:
            result["reason"] = self.reason
        return result


__all__ = [
    "AGENT_AND_WORKFLOW",
    "AGENT_ID_INVALID",
    "AGENT_NOT_FOUND",
    "AGENT_TURN_TASK_TYPES",
    "AGENT_WORKSPACE_MISMATCH",
    "CONFIG_INVALID",
    "INSTRUCTION_MISSING",
    "PROMPT_INVALID",
    "TYPE_UNSUPPORTED",
    "ActionAdmissionError",
    "WorkflowPhasePreparationError",
]
