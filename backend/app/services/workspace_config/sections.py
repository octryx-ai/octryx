"""Normalizers of the config sections whose rules need nothing above the lower contracts."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from types import MappingProxyType
from typing import Any

from fastapi import HTTPException

from ...tool_contracts.visibility import normalized_tool_policy, tool_policy_has_rules
from ..workflow_run_contracts import spec_approval, triage_routes

_READ_ONLY_TOOL_POLICY_VALUES = {"read_only", "read-only", "readonly", "viewer"}


def normalize_triage_routing_section(value: Any) -> Any:
    try:
        return triage_routes.normalize_config_value(value)
    except triage_routes.RoutingSettingsError as error:
        raise HTTPException(
            status_code=400, detail={"errors": [{"code": error.code, "field": error.field}]}
        ) from None


def _spec_approval_section(value: Any) -> str:
    try:
        return spec_approval.normalize_spec_approval(value)
    except ValueError as error:
        raise HTTPException(
            status_code=400, detail={"errors": [{"code": "spec_approval_invalid", "message": str(error)}]}
        ) from None


def _tool_policy_section(value: Any) -> dict[str, Any]:
    policy = value if isinstance(value, dict) else {}
    normalized = normalized_tool_policy(policy)
    mode = str(policy.get("mode") or "").strip().lower()
    if mode in _READ_ONLY_TOOL_POLICY_VALUES:
        normalized["mode"] = mode
    if isinstance(policy.get("read_only_tools_only"), bool):
        normalized["read_only_tools_only"] = policy["read_only_tools_only"]
    if isinstance(policy.get("allow_write_tools"), bool):
        normalized["allow_write_tools"] = policy["allow_write_tools"]
    return normalized if tool_policy_has_rules(normalized) or len(normalized) > 5 else {}


def _object_section(value: Any) -> dict[str, Any]:
    return dict(value) if isinstance(value, dict) else {}


LOWER_SECTION_NORMALIZERS: Mapping[str, Callable[[Any], Any]] = MappingProxyType({
    triage_routes.CONFIG_KEY: normalize_triage_routing_section,
    spec_approval.SPEC_APPROVAL_CONFIG_KEY: _spec_approval_section,
    "tool_policy": _tool_policy_section,
    "repo_code_quality": _object_section,
    "tts": _object_section,
    "stt": _object_section,
})


__all__ = ["LOWER_SECTION_NORMALIZERS", "normalize_triage_routing_section"]
