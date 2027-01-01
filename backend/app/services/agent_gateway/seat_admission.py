"""Seat admission rules applied by the policy compiler and live gateway."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from app.services.data_classification.policy_rules import LevelRules

from ..agent_gateway.seat_policy_keys import REQUIRES_GOVERNED_KEY, SEAT_MODE_FORBIDDEN, SEAT_MODE_KEY
from ..data_classification.levels import level_registry
from ..policy_evaluation.cedar_text import GeneratedPolicy, literal, policy
from ..policy_evaluation.engine import CedarRequest, entity_value
from ..policy_evaluation.entities import (
    principal_entities,
    workspace_entity,
)
from ..policy_evaluation.point_building import bound_principal as _bound_principal
from ..policy_evaluation.point_building import point_question as _query
from ..policy_evaluation.point_query import PointQuery
from ..policy_evaluation.request_principal import Principal
from ..policy_evaluation.schema import (
    ACTION_USE_SEAT,
)

FORBID = "forbid"
PERMIT = "permit"
POINT_SEAT = "seat"
HAS_CLASSIFICATION = "context.workspace has classification"


def _level(level: str) -> str:
    return f"{HAS_CLASSIFICATION} && context.workspace.classification == {literal(level)}"


def platform_seat_policies() -> list[GeneratedPolicy]:
    return [
            policy("platform:seat-permit", PERMIT, actions=[ACTION_USE_SEAT]),
            policy("platform:seat-classification-unresolved", FORBID, actions=[ACTION_USE_SEAT],
                   unless=[HAS_CLASSIFICATION]),
            policy("platform:seat-workspace-requires-governed-routing", FORBID, actions=[ACTION_USE_SEAT],
                   when=["resource.requires_governed_routing"]),
            policy("platform:seat-mode-forbidden", FORBID, actions=[ACTION_USE_SEAT],
                   unless=['resource.seat_mode == "allowed"']),
        ]

def seat_level_policies(level: str, *, seat_allowed: bool, requires_governed_routing: bool) -> list[GeneratedPolicy]:
    policies: list[GeneratedPolicy] = []
    if not seat_allowed:
        policies.append(policy(f"classification:{level}:seat-not-allowed", FORBID, actions=[ACTION_USE_SEAT],
                               when=[_level(level)]))
    if requires_governed_routing:
        policies.append(policy(f"classification:{level}:requires-governed-routing", FORBID,
                               actions=[ACTION_USE_SEAT], when=[_level(level)]))
    return policies


def seat_query(
    *, workspace_id: str | None, level: str | None, rules: LevelRules | None, raw_policy: Mapping[str, Any],
    user_id: str | None = None, principal: Principal | None = None,
) -> PointQuery:
    resolved = level if rules is not None and level else None
    workspace, workspace_record = workspace_entity(
        workspace_id, classification=resolved, classification_rank=level_registry().rank(resolved),
        seat_mode=str(raw_policy.get(SEAT_MODE_KEY, SEAT_MODE_FORBIDDEN)),
        requires_governed_routing=raw_policy.get(REQUIRES_GOVERNED_KEY) is True,
    )
    principal, principal_records = principal or (principal_entities(user_id) if user_id else None) \
        or _bound_principal()
    policies = platform_seat_policies()
    if resolved and rules is not None:
        policies += seat_level_policies(resolved, seat_allowed=rules.seat_allowed,
                                        requires_governed_routing=rules.requires_governed_routing)
    request = CedarRequest(principal, ACTION_USE_SEAT, workspace, {"workspace": entity_value(workspace)})
    return _query(POINT_SEAT, ACTION_USE_SEAT, workspace, principal, workspace.label(), policies, [request],
                  [*principal_records, workspace_record])
