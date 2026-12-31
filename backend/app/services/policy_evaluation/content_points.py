"""Cedar queries of the content points: a model request or a tool result with what the scan found."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from .cedar_text import GeneratedPolicy, literal, policy
from .engine import CedarRequest, EntityRef, entity_value
from .entities import model_alias_entity, tool_entity, with_sensitive
from .model_admission import (
    POINT_MODEL_ADMISSION,
    model_level_policies,
    platform_model_policies,
    workspace_model_policies,
)
from .point_building import bound_principal, classified_workspace, point_question
from .point_query import PointQuery
from .request_principal import Principal
from .schema import (
    ACTION_CALL_MODEL,
    ACTION_RECEIVE_TOOL_RESULT,
    ROUTE_GOVERNED,
    ROUTE_SEAT,
    SEAT_MODEL_PREFIX,
)

POINT_TOOL_RESULT = "tool_result"
SECRETS_POLICY_ID = "platform:secrets-never-leave"


def platform_content_policies() -> list[GeneratedPolicy]:
    return [
            policy(SECRETS_POLICY_ID, "forbid", actions=[ACTION_CALL_MODEL],
                   when=['context.content.detected.contains("secrets")']),
            policy("platform:seat-route-permit", "permit", actions=[ACTION_CALL_MODEL],
                   when=[f"context.route == {literal(ROUTE_SEAT)}"]),
            policy("platform:tool-result-permit", "permit", actions=[ACTION_RECEIVE_TOOL_RESULT]),
        ]


def _principal(principal: Principal | None, sensitive: Iterable[str]) -> tuple[EntityRef, list[Mapping[str, Any]]]:
    ref, records = principal or bound_principal()
    return ref, with_sensitive(ref, records, sensitive)


def model_content_query(
    *, route: str, alias: str, content: Mapping[str, Any], approved_for: Iterable[str] = (),
    admission: Any = None, workspace_id: str | None = None, classification: Any = None,
    principal: Principal | None = None, sensitive: Iterable[str] = (), secret_policy: bool = True,
) -> PointQuery:
    if route not in (ROUTE_GOVERNED, ROUTE_SEAT) or (route == ROUTE_GOVERNED and admission is None):
        raise ValueError("content_route_invalid")  # a governed question needs its admission; no silent seat
    if route == ROUTE_GOVERNED:
        level, (workspace, workspace_record) = classified_workspace(admission.project_id,
                                                                     admission.data_classification)
        verified = bool(admission.verified)
        policies = platform_model_policies() + platform_content_policies()
        if level:
            policies += model_level_policies(level, admission.level_model_aliases.get(level))
        if verified:
            policies += workspace_model_policies(workspace.id, admission.policy)
        principal = principal or getattr(admission, "principal", None)
        resource, resource_record = model_alias_entity(alias, approved_for)
    else:
        _level, (workspace, workspace_record) = classified_workspace(workspace_id, classification)
        verified = True
        policies = platform_content_policies()
        resource, resource_record = model_alias_entity(f"{SEAT_MODEL_PREFIX}{alias}")
    if not secret_policy:
        policies = [item for item in policies if item.policy_id != SECRETS_POLICY_ID]
    ref, records = _principal(principal, sensitive)
    context = {"workspace": entity_value(workspace), "admission_verified": verified, "route": route,
               "content": dict(content)}
    request = CedarRequest(ref, ACTION_CALL_MODEL, resource, context)
    return point_question(POINT_MODEL_ADMISSION, ACTION_CALL_MODEL, workspace, ref, f"{route} {resource.label()}",
                          policies, [request], [*records, workspace_record, resource_record])


def tool_result_query(
    *, tool_name: str, family: str | None, origin: str, content: Mapping[str, Any], workspace_id: str | None,
    classification: Any = None, connections: Iterable[str] = (), principal: Principal | None = None,
    sensitive: Iterable[str] = (),
) -> PointQuery:
    _level, (workspace, workspace_record) = classified_workspace(workspace_id, classification)
    resource, resource_record = tool_entity(tool_name, family)
    ref, records = _principal(principal, sensitive)
    context = {"workspace": entity_value(workspace), "origin": origin, "content": dict(content),
               "connections": sorted({str(item) for item in connections})}
    request = CedarRequest(ref, ACTION_RECEIVE_TOOL_RESULT, resource, context)
    return point_question(POINT_TOOL_RESULT, ACTION_RECEIVE_TOOL_RESULT, workspace, ref, f"{origin} {resource.label()}",
                  platform_content_policies(), [request], [*records, workspace_record, resource_record])


__all__ = ["model_content_query", "tool_result_query"]
