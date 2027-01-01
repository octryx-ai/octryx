"""What a classification rule needs to know about a tool: its connector family, whether it writes or reads logs."""

from __future__ import annotations

import shlex
from collections.abc import Mapping
from typing import Any

from ...tool_contracts.catalog import TOOL_NAMES_BY_DOMAIN
from ...tool_contracts.kubectl_args import parse_kubectl_args
from ...tool_contracts.kubectl_read_only import kubectl_is_read_only
from ...tool_contracts.metadata import get_tool_definition_metadata
from .policy_rules import CONNECTOR_FAMILIES

LOG_READING_TOOLS = frozenset({"get_pod_logs", "get_aws_ec2_logs", "get_aws_lambda_logs"})
_KUBERNETES_TOOL_NAMES = frozenset(TOOL_NAMES_BY_DOMAIN.get("kubernetes", ()))


def tool_connector_family(tool_name: str) -> str | None:
    if tool_name in _KUBERNETES_TOOL_NAMES:
        return "kubernetes"
    metadata = get_tool_definition_metadata(tool_name)
    connector = str(metadata.connector or "").strip().lower()
    return connector if metadata.owner_type == "connector" and connector in CONNECTOR_FAMILIES else None


def _kubectl_args(params: Mapping[str, Any] | None) -> list[str]:
    raw = (params or {}).get("args")
    if isinstance(raw, str):
        try:
            return shlex.split(raw)
        except ValueError:
            return raw.split()
    return [str(item) for item in raw] if isinstance(raw, list) else []


def tool_writes(tool_name: str, params: Mapping[str, Any] | None) -> bool:
    if tool_name == "run_kubectl":
        args = _kubectl_args(params)
        # Fail closed: anything that is not a read-only kubectl command counts as a write.
        return bool(args) and not kubectl_is_read_only(args)
    metadata = get_tool_definition_metadata(tool_name)
    return metadata.risk in {"write", "admin"} or metadata.mutates_state or metadata.change_only


def tool_reads_logs(tool_name: str, params: Mapping[str, Any] | None) -> bool:
    if tool_name in LOG_READING_TOOLS:
        return True
    if tool_name == "run_kubectl":
        # The command kubectl resolves past any leading flags (``-n payments logs …``); ambiguous counts as logs.
        args = _kubectl_args(params)
        if not args:
            return False
        parsed = parse_kubectl_args(args)
        return parsed is None or (parsed.path[:1] == ["logs"])
    if tool_name == "aws_read_operation":
        return str((params or {}).get("service") or "").strip().lower() == "logs"
    return False


__all__ = ["LOG_READING_TOOLS", "tool_connector_family", "tool_reads_logs", "tool_writes"]
