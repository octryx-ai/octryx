"""The closed names of the platform agents and their runtime preferences."""

from __future__ import annotations

ASSISTANT = "assistant"
ENGINEER = "engineer"
REVIEWER = "reviewer"
PLATFORM_AGENT_KEYS: tuple[str, ...] = (ASSISTANT, ENGINEER, REVIEWER)

RUNTIME_GENERAL = "general"
RUNTIME_CODING = "coding"
RUNTIME_PREFERENCES: frozenset[str] = frozenset({RUNTIME_GENERAL, RUNTIME_CODING})


def is_platform_agent_key(key: object) -> bool:
    return str(key or "") in PLATFORM_AGENT_KEYS


def agent_mode_of(payload: object) -> str:
    data = payload if isinstance(payload, dict) else {}
    if is_platform_agent_key(data.get("builtinKey")):
        return ""
    return str(data.get("agentType") or data.get("agent_type") or "")


__all__ = [
    "ASSISTANT",
    "ENGINEER",
    "PLATFORM_AGENT_KEYS",
    "REVIEWER",
    "RUNTIME_CODING",
    "RUNTIME_GENERAL",
    "RUNTIME_PREFERENCES",
    "agent_mode_of",
    "is_platform_agent_key",
]
