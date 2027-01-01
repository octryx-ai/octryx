"""The background tasks that can have their own model, and how the stored choice reads."""

from __future__ import annotations

import json

TASK_MODELS_KEY = "runtime.task_models"

TASK_SUMMARIZE = "summarize"
TASK_MEMORY = "memory"
TASK_EXTRACT = "extract"
TASK_KNOWLEDGE_GRAPH = "knowledge_graph"
TASK_SECURITY_REVIEW = "security_review"
TASKS: tuple[tuple[str, str], ...] = (
    (TASK_SUMMARIZE, "Conversation summaries"),
    (TASK_MEMORY, "Memory (episode summaries)"),
    (TASK_EXTRACT, "Task extraction from chat"),
    (TASK_KNOWLEDGE_GRAPH, "Knowledge graph extraction"),
    (TASK_SECURITY_REVIEW, "Security analyzer"),
)
TASK_KEYS = frozenset(key for key, _label in TASKS)


def decode_task_models(raw: str | None) -> dict[str, str]:
    try:
        value = json.loads(raw) if raw else {}
    except ValueError:
        return {}
    if not isinstance(value, dict):
        return {}
    return {str(task): str(key) for task, key in value.items() if task in TASK_KEYS and isinstance(key, str) and key}


__all__ = [
    "TASKS",
    "TASK_EXTRACT",
    "TASK_KEYS",
    "TASK_KNOWLEDGE_GRAPH",
    "TASK_MEMORY",
    "TASK_MODELS_KEY",
    "TASK_SECURITY_REVIEW",
    "TASK_SUMMARIZE",
    "decode_task_models",
]
