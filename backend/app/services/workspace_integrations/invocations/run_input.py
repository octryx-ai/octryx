"""An Action run another application started (an invocation): its input goes beside the Action's instruction."""

from __future__ import annotations

from typing import Any

from ...content_security.untrusted_fence import untrusted_section

INVOCATION_INPUT_KEY = "invocation_input"
TRIGGER_INVOCATION = "invocation"


def invocation_input_of(task_run: Any) -> dict[str, Any] | None:
    if getattr(task_run, "trigger_type", None) != TRIGGER_INVOCATION:
        return None
    payload = task_run.input_ if isinstance(task_run.input_, dict) else {}
    value = payload.get(INVOCATION_INPUT_KEY)
    return value if isinstance(value, dict) and value else None


def invocation_prompt(prompt: str, task_run: Any) -> str:
    value = invocation_input_of(task_run)
    if value is None:
        return prompt
    return (f"{prompt.rstrip()}\n\nThis run was started by another application with this input.\n"
            f"{untrusted_section('invocation input', value, source='the calling application')}")


__all__ = ["INVOCATION_INPUT_KEY", "TRIGGER_INVOCATION", "invocation_input_of", "invocation_prompt"]
