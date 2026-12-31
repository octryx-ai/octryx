"""Cedar tool admission, shared by synchronous enforcement and the policy compiler."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from ..data_classification.levels import level_registry
from ..data_classification.policy_rules import ACCESS_NONE, ACCESS_READ, CONNECTOR_FAMILIES
from ..data_classification.tool_facts import tool_connector_family, tool_reads_logs, tool_writes
from .cedar_text import GeneratedPolicy, entity, literal, policy
from .engine import CedarRequest, entity_value
from .entities import tool_entity, workspace_entity
from .point_building import bound_principal, point_question
from .point_query import PointQuery
from .request_principal import Principal
from .schema import ACTION_CALL_TOOL, ACTION_READ_CONNECTOR, ACTION_WRITE_CONNECTOR, ENTITY_CONNECTOR_FAMILY

POINT_TOOL_ADMISSION = "tool_admission"
TOOL_ACTIONS = (ACTION_CALL_TOOL, ACTION_READ_CONNECTOR, ACTION_WRITE_CONNECTOR)
CONNECTOR_ACTIONS = (ACTION_READ_CONNECTOR, ACTION_WRITE_CONNECTOR)


def platform_tool_policy() -> GeneratedPolicy:
    return policy("platform:tool-permit", "permit", actions=TOOL_ACTIONS)


def _level(level: str) -> str:
    return f"context.workspace has classification && context.workspace.classification == {literal(level)}"


def tool_level_policies(
    level: str, *, connectors: Mapping[str, str], log_masking_required: bool
) -> list[GeneratedPolicy]:
    policies: list[GeneratedPolicy] = []
    if log_masking_required:
        policies.append(policy(f"classification:{level}:log-masking-not-available", "forbid", actions=TOOL_ACTIONS,
                               when=[_level(level), "context.reads_logs"]))
    for family in CONNECTOR_FAMILIES:
        access = connectors.get(family)
        resource = f"resource in {entity(ENTITY_CONNECTOR_FAMILY, family)}"
        if access == ACCESS_NONE:
            policies.append(policy(f"classification:{level}:connector:{family}:none", "forbid",
                                   actions=CONNECTOR_ACTIONS, resource=resource, when=[_level(level)]))
        elif access == ACCESS_READ:
            policies.append(policy(f"classification:{level}:connector:{family}:read-only", "forbid",
                                   actions=[ACTION_WRITE_CONNECTOR], resource=resource, when=[_level(level)]))
    return policies


def tool_query(
    tool_name: str, section: Mapping[str, Any] | None, params: Mapping[str, Any] | None, *,
    principal: Principal | None = None, connections: Iterable[str] = (),
) -> PointQuery:
    name = str(tool_name or "").strip()
    section = section if isinstance(section, Mapping) else {}
    level = str(section["level"]) if section.get("level") else None
    workspace, workspace_record = workspace_entity(section.get("workspace_id") if level else None,
                                                   classification=level,
                                                   classification_rank=level_registry().rank(level))
    family = tool_connector_family(name)
    writes = tool_writes(name, params)
    action = (ACTION_WRITE_CONNECTOR if writes else ACTION_READ_CONNECTOR) if family else ACTION_CALL_TOOL
    resource, resource_record = tool_entity(name, family)
    principal, principal_records = principal or bound_principal()
    policies = [platform_tool_policy()]
    if level:
        policies += tool_level_policies(level, connectors=section.get("connectors") or {},
                                        log_masking_required=section.get("log_masking_required") is True)
    context = {"workspace": entity_value(workspace), "reads_logs": tool_reads_logs(name, params), "writes": writes,
               "connections": sorted({str(item) for item in connections})}
    request = CedarRequest(principal, action, resource, context)
    return point_question(POINT_TOOL_ADMISSION, action, workspace, principal, resource.label(), policies, [request],
                  [*principal_records, workspace_record, resource_record])
