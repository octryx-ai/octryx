"""The Cedar question of a model alias admission and the policies that decide it."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from .cedar_text import (
    FORBID,
    PERMIT,
    GeneratedPolicy,
    level_condition,
    policy,
    string_set,
    workspace_condition,
)
from .engine import CedarRequest, entity_value
from .entities import model_alias_entity
from .point_building import bound_principal, classified_workspace, point_question
from .point_query import PointQuery
from .request_principal import Principal
from .runtime_state import current_state
from .schema import ACTION_CALL_MODEL, ROUTE_GOVERNED

POINT_MODEL_ADMISSION = "model_admission"

# ``context.content`` of a decision that carries no content (the content-free admission of an alias).
EMPTY_CONTENT: Mapping[str, Any] = {"scanned": False, "complete": True, "detected": [], "categories": [],
                                    "findings": 0, "sources": []}


def platform_model_policies() -> list[GeneratedPolicy]:
    return [
        policy("platform:model-admission-unverified", FORBID, actions=[ACTION_CALL_MODEL],
               unless=["context.admission_verified"]),
        policy("platform:model-alias-missing", FORBID, actions=[ACTION_CALL_MODEL],
               when=['resource.alias == ""']),
    ]


def model_level_policies(level: str, allowed_aliases: Iterable[str] | None) -> list[GeneratedPolicy]:
    if allowed_aliases is None:
        return []
    aliases = sorted(set(allowed_aliases))
    conditions = [level_condition(level)]
    if aliases:  # an empty list admits no alias at this level (and Cedar has no typed empty set literal)
        conditions.append(f"!{string_set(aliases)}.contains(resource.alias)")
    return [policy(f"classification:{level}:model-aliases", FORBID, actions=[ACTION_CALL_MODEL], when=conditions)]


def _normalized_aliases(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return sorted({str(item or "").strip() for item in value if str(item or "").strip()})


def workspace_model_policies(workspace_id: str, model_policy: Mapping[str, Any] | None) -> list[GeneratedPolicy]:
    source = model_policy if isinstance(model_policy, Mapping) else {}
    scope = workspace_condition(workspace_id)
    prefix = f"workspace:{workspace_id}"
    policies: list[GeneratedPolicy] = []
    denied = _normalized_aliases(source.get("denied_aliases"))
    if denied:
        policies.append(policy(f"{prefix}:model-denied", FORBID, actions=[ACTION_CALL_MODEL],
                               when=[scope, f"{string_set(denied)}.contains(resource.alias)"]))
    allowed = _normalized_aliases(source.get("allowed_aliases"))
    if allowed:
        policies.append(policy(f"{prefix}:model-granted", PERMIT, actions=[ACTION_CALL_MODEL],
                               when=[scope, f"{string_set(allowed)}.contains(resource.alias)"]))
    if source.get("allow_all_admitted_aliases") is True:
        policies.append(policy(f"{prefix}:model-allow-all", PERMIT, actions=[ACTION_CALL_MODEL], when=[scope]))
    return policies


def alias_approved_for(alias: str) -> frozenset[str]:
    return frozenset(current_state().alias_approvals.get(alias, frozenset()))


def model_query(admission: Any, alias: str | None, *, principal: Principal | None = None) -> PointQuery:
    normalized = str(alias or "").strip()
    verified = bool(admission.verified)
    level, (workspace, workspace_record) = classified_workspace(admission.project_id, admission.data_classification)
    principal, principal_records = principal or getattr(admission, "principal", None) or bound_principal()
    resource, resource_record = model_alias_entity(normalized, alias_approved_for(normalized))
    policies = platform_model_policies()
    if level:
        policies += model_level_policies(level, admission.level_model_aliases.get(level))
    if verified:
        policies += workspace_model_policies(workspace.id, admission.policy)
    request = CedarRequest(principal, ACTION_CALL_MODEL, resource,
                           {"workspace": entity_value(workspace), "admission_verified": verified,
                            "route": ROUTE_GOVERNED, "content": dict(EMPTY_CONTENT)})
    return point_question(POINT_MODEL_ADMISSION, ACTION_CALL_MODEL, workspace, principal, resource.label(), policies,
                          [request], [*principal_records, workspace_record, resource_record])


__all__ = [
    "EMPTY_CONTENT",
    "POINT_MODEL_ADMISSION",
    "alias_approved_for",
    "model_level_policies",
    "model_query",
    "platform_model_policies",
    "workspace_model_policies",
]
