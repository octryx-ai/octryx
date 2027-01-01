"""The stored ``runtime_policy`` section of a Workspace, as every config write checks it."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException

from .service import normalize_runtime_policy_config

RUNTIME_POLICY_CONFIG_KEY = "runtime_policy"


def normalize_runtime_policy_section(value: Any) -> dict[str, Any]:
    if isinstance(value, dict) and "tool_policy" in value:
        raise HTTPException(
            status_code=400, detail="runtime_policy.tool_policy: set the project's tool_policy instead."
        )
    return normalize_runtime_policy_config(value if isinstance(value, dict) else {})


__all__ = ["RUNTIME_POLICY_CONFIG_KEY", "normalize_runtime_policy_section"]
