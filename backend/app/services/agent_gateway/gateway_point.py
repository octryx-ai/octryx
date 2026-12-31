"""The Cedar query of the gateway ``tool_rules`` check (``POINT_GATEWAY_TOOL_CHECK``)."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from typing import Any

from ..agent_gateway.policy import GatewayPolicy
from ..policy_evaluation.classified import ResolvedClassification
from ..policy_evaluation.engine import CedarRequest, EntityRef, entity_value
from ..policy_evaluation.entities import command_entity, path_entity
from ..policy_evaluation.point_building import classified_workspace as _classified_workspace
from ..policy_evaluation.point_building import point_question as _query
from ..policy_evaluation.point_query import PointQuery
from ..policy_evaluation.schema import ACTION_READ_PATH, ACTION_RUN_COMMAND, ACTION_WRITE_PATH, POINT_GATEWAY
from .cedar_rules import platform_gateway_policy, workspace_gateway_policies

POINT_GATEWAY_TOOL_CHECK = "gateway_tool_check"

WRITE_PATH_TOOLS = frozenset({"Edit", "Write", "MultiEdit", "NotebookEdit"})
MAX_LOG_RESOURCE_CHARS = 240


def arguments_digest(tool_input: Mapping[str, Any]) -> str:
    canonical = json.dumps(tool_input, sort_keys=True, ensure_ascii=False, default=str)
    return "sha256:" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


def gateway_query(
    *, workspace_id: str, gateway: GatewayPolicy, hook_input: Mapping[str, Any], principal: EntityRef,
    principal_records: Sequence[Mapping[str, Any]], classification: ResolvedClassification | None = None,
) -> PointQuery:
    from ..agent_gateway.tool_check import PATH_FIELDS, candidate_paths, shell_command
    from ..command_analysis.command_parser import command_segments

    tool_name = str(hook_input.get("tool_name") or "")
    tool_input = hook_input.get("tool_input") if isinstance(hook_input.get("tool_input"), dict) else {}
    cwd = str(hook_input.get("cwd") or "")
    _level, (workspace, workspace_record) = _classified_workspace(workspace_id, classification)
    context = {"workspace": entity_value(workspace), "tool": tool_name, "point": POINT_GATEWAY}
    requests: list[CedarRequest] = []
    records: list[Mapping[str, Any]] = [*principal_records, workspace_record]
    labels: list[str] = []
    programs: list[str] = []
    command = shell_command(tool_name, tool_input)
    if command is not None:
        segments = command_segments(command)
        built = [command_entity("unparseable", None, command)] if segments is None else [
            command_entity(f"segment-{index}", segment) for index, segment in enumerate(segments)
        ]
        for ref, record in built:
            requests.append(CedarRequest(principal, ACTION_RUN_COMMAND, ref, context))
            records.append(record)
            labels.append(str(record["attrs"]["line"]))
            programs.append(str(record["attrs"]["program"]) or "unparseable")
    path_action = ACTION_WRITE_PATH if tool_name in WRITE_PATH_TOOLS else ACTION_READ_PATH
    for field in PATH_FIELDS:
        value = tool_input.get(field)
        if not isinstance(value, str):
            continue
        for path in candidate_paths(value, cwd):
            ref, record = path_entity(f"path-{len(requests)}", path)
            requests.append(CedarRequest(principal, path_action, ref, context))
            records.append(record)
            labels.append(path)
    action = ACTION_RUN_COMMAND if command is not None else path_action
    policies = [platform_gateway_policy()] + workspace_gateway_policies(workspace.id, gateway).policies
    resource = f"{tool_name}: " + " | ".join(labels) if labels else tool_name
    log_resource = " ".join(part for part in (tool_name, " | ".join(dict.fromkeys(programs)),
                                              f"args {arguments_digest(tool_input)}") if part)
    return _query(POINT_GATEWAY_TOOL_CHECK, action, workspace, principal, resource, policies, requests, records,
                  log_resource=log_resource[:MAX_LOG_RESOURCE_CHARS])


__all__ = ["arguments_digest", "gateway_query"]
