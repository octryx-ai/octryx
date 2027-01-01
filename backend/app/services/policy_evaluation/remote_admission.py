"""Cedar admission for remote embedding and reranking, shared with the policy compiler."""

from __future__ import annotations

from typing import Any

from ..data_classification.levels import level_registry
from ..data_classification.policy_rules import LevelRules
from ..data_policy_contract import normalized_classification
from .cedar_text import GeneratedPolicy, literal, policy
from .classified import ResolvedClassification
from .engine import CedarRequest, entity_value
from .entities import remote_model_entity
from .point_building import bound_principal, classified_workspace, point_question
from .point_query import PointQuery
from .request_principal import Principal
from .schema import ACTION_USE_REMOTE_EMBEDDINGS, ACTION_USE_RERANKER

POINT_REMOTE_MODEL = "remote_model"
REMOTE_KIND_RERANKER = "reranker"
REMOTE_ACTIONS = (ACTION_USE_RERANKER, ACTION_USE_REMOTE_EMBEDDINGS)


def platform_remote_policies() -> list[GeneratedPolicy]:
    return [
            policy("platform:remote-model-permit", "permit", actions=REMOTE_ACTIONS),
            policy("platform:remote-model-classification-unresolved", "forbid", actions=REMOTE_ACTIONS,
                   unless=["context.workspace has classification_rank"]),
            policy("platform:remote-model-class-unknown", "forbid", actions=REMOTE_ACTIONS,
                   unless=["resource has data_policy_rank"]),
            policy("platform:remote-model-class-insufficient", "forbid", actions=REMOTE_ACTIONS,
                   when=["context.workspace has classification_rank", "resource has data_policy_rank",
                         "context.workspace.classification_rank > resource.data_policy_rank"]),
        ]


def _level(level: str) -> str:
    return f"context.workspace has classification && context.workspace.classification == {literal(level)}"


def remote_level_policies(
    level: str, *, reranker_allowed: bool, remote_embeddings_allowed: bool
) -> list[GeneratedPolicy]:
    policies: list[GeneratedPolicy] = []
    if not reranker_allowed:
        policies.append(policy(f"classification:{level}:reranker-forbidden", "forbid", actions=[ACTION_USE_RERANKER],
                               when=[_level(level)]))
    if not remote_embeddings_allowed:
        policies.append(policy(f"classification:{level}:remote-embeddings-forbidden", "forbid",
                               actions=[ACTION_USE_REMOTE_EMBEDDINGS], when=[_level(level)]))
    return policies


def remote_query(
    *, project_id: str, classification: ResolvedClassification, data_policy_class: Any, model_kind: str,
    rules: LevelRules | None, principal: Principal | None = None,
) -> PointQuery:
    action = ACTION_USE_RERANKER if model_kind == REMOTE_KIND_RERANKER else ACTION_USE_REMOTE_EMBEDDINGS
    level, (workspace, workspace_record) = classified_workspace(project_id, classification)
    alias_class = normalized_classification(data_policy_class)
    levels = level_registry()
    rank = levels.rank(alias_class) if alias_class in levels.model_levels() else None
    resource, resource_record = remote_model_entity(model_kind, alias_class, rank)
    principal, principal_records = principal or bound_principal()
    policies = platform_remote_policies()
    if level and rules is not None:
        policies += remote_level_policies(level, reranker_allowed=rules.reranker_allowed,
                                          remote_embeddings_allowed=rules.remote_embeddings_allowed)
    request = CedarRequest(principal, action, resource, {"workspace": entity_value(workspace)})
    return point_question(POINT_REMOTE_MODEL, action, workspace, principal, resource.label(), policies, [request],
                  [*principal_records, workspace_record, resource_record])
