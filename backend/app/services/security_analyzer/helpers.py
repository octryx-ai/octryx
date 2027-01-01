"""Low-level parsing and scoring helpers used by security analyzers."""

from __future__ import annotations

import json
import re
from typing import Any

from app.tool_contracts.context import ToolContext

from ..command_analysis.command_text import command_text_and_tokens as command_text_and_tokens  # previous import path


def _capability_type(context: ToolContext) -> str:
    from ..run_capability import enforced_run_capability_class, guardrail_capability_type

    return guardrail_capability_type(enforced_run_capability_class(context) or "")


def _contains_dangerous_pattern(command_text: str, patterns: list[str]) -> str | None:
    for pattern in patterns:
        if re.search(pattern, command_text, flags=re.IGNORECASE):
            return pattern
    return None


def _extract_json_object(payload: str) -> dict[str, Any]:
    text = str(payload or "").strip()
    if not text:
        return {}
    try:
        data = json.loads(text)
        return data if isinstance(data, dict) else {}
    except (json.JSONDecodeError, TypeError, ValueError):
        pass
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        return {}
    try:
        data = json.loads(match.group(0))
    except (json.JSONDecodeError, TypeError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}
