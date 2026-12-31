"""The baseline policy set, generated from today's policy sources."""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from app.services.data_classification.policy_rules import (
    ACCESS_NONE,
    ACCESS_READ,
    CONNECTOR_FAMILIES,
    ClassificationPolicy,
    LevelRules,
)

from ..agent_gateway.cedar_rules import (
    CLIENT_TOOL_ACTIONS,
    GatewayTranslation,
    platform_gateway_policy,
    workspace_gateway_policies,
)
from ..agent_gateway.policy import GatewayPolicy
from ..agent_gateway.seat_admission import platform_seat_policies, seat_level_policies
from ..data_classification.levels import level_registry
from ..devices.device_translator import device_level_policies, device_platform_policies, workspace_device_policies
from ..policy_evaluation.cedar_text import GeneratedPolicy, entity, literal, policy
from ..policy_evaluation.content_points import SECRETS_POLICY_ID, platform_content_policies
from ..policy_evaluation.model_admission import (
    model_level_policies,
    platform_model_policies,
    workspace_model_policies,
)
from ..policy_evaluation.remote_admission import REMOTE_ACTIONS, platform_remote_policies, remote_level_policies
from ..policy_evaluation.schema import (
    ACTION_CALL_MODEL,
    ACTION_RUN_ON_DEVICE,
    ACTION_USE_REMOTE_EMBEDDINGS,
    ACTION_USE_RERANKER,
    ACTION_USE_SEAT,
    ACTION_WRITE_CONNECTOR,
    ENTITY_CONNECTOR_FAMILY,
    ENTITY_WORKSPACE,
    SCHEMA_VERSION,
)
from ..policy_evaluation.tool_admission import (
    CONNECTOR_ACTIONS,
    TOOL_ACTIONS,
    platform_tool_policy,
    tool_level_policies,
)

FAMILY_SEAT = "seat"
FAMILY_MODEL = "model"
FAMILY_REMOTE = "remote"
FAMILY_TOOL = "tool"
FAMILY_GATEWAY = "gateway"
FAMILY_CONTENT = "content"
FAMILY_DEVICE = "device"
FAMILIES: tuple[str, ...] = (FAMILY_SEAT, FAMILY_MODEL, FAMILY_REMOTE, FAMILY_TOOL, FAMILY_GATEWAY, FAMILY_CONTENT,
                            FAMILY_DEVICE)


FORBID = "forbid"
PERMIT = "permit"
HAS_CLASSIFICATION = "context.workspace has classification"


def _level(level: str) -> str:
    return f"{HAS_CLASSIFICATION} && context.workspace.classification == {literal(level)}"


def _workspace(workspace_id: str) -> str:
    return f"context.workspace == {entity(ENTITY_WORKSPACE, workspace_id)}"


# --- platform invariants ---------------------------------------------------------------------------------------


def platform_policies(families: Iterable[str] = FAMILIES) -> list[GeneratedPolicy]:
    wanted = set(families)
    policies: list[GeneratedPolicy] = []
    if FAMILY_SEAT in wanted:
        policies += platform_seat_policies()
    if FAMILY_MODEL in wanted:
        policies += platform_model_policies()
    if FAMILY_REMOTE in wanted:
        policies += platform_remote_policies()
    if FAMILY_TOOL in wanted:
        policies.append(platform_tool_policy())
    if FAMILY_GATEWAY in wanted:
        policies.append(platform_gateway_policy())
    if FAMILY_CONTENT in wanted:
        policies += platform_content_policies()
    if FAMILY_DEVICE in wanted:
        policies += device_platform_policies()
    return policies


# --- the classification policy matrix ---------------------------------------------------------------------------


def no_model_policies(level: str, families: Iterable[str] = FAMILIES) -> list[GeneratedPolicy]:
    registry = level_registry()
    this = registry.get(level)
    if this is None or this.models_allowed or not any(
            other.models_allowed and other.rank > this.rank for other in registry.levels):
        return []
    policies: list[GeneratedPolicy] = []
    if FAMILY_MODEL in families:
        policies.append(policy(f"classification:{level}:no-models", FORBID, actions=[ACTION_CALL_MODEL],
                               when=[_level(level)]))
    if FAMILY_REMOTE in families:
        policies.append(policy(f"classification:{level}:no-remote-models", FORBID, actions=REMOTE_ACTIONS,
                               when=[_level(level)]))
    return policies


def level_policies(level: str, rules: LevelRules, families: Iterable[str] = FAMILIES) -> list[GeneratedPolicy]:
    wanted = set(families)
    policies: list[GeneratedPolicy] = []
    if FAMILY_SEAT in wanted:
        policies += seat_level_policies(level, seat_allowed=rules.seat_allowed,
                                        requires_governed_routing=rules.requires_governed_routing)
    if FAMILY_MODEL in wanted:
        policies += model_level_policies(level, rules.allowed_model_aliases)
    if FAMILY_REMOTE in wanted:
        policies += remote_level_policies(level, reranker_allowed=rules.reranker_allowed,
                                          remote_embeddings_allowed=rules.remote_embeddings_allowed)
    if FAMILY_TOOL in wanted:
        connectors = {family: rules.connector_access(family) for family in CONNECTOR_FAMILIES}
        policies += tool_level_policies(level, connectors=connectors,
                                        log_masking_required=rules.log_masking_required)
    if FAMILY_DEVICE in wanted:
        policies += device_level_policies(level, device_runs_allowed=rules.device_runs_allowed)
    policies += no_model_policies(level, wanted)
    return policies


def matrix_policies(matrix: ClassificationPolicy) -> list[GeneratedPolicy]:
    policies: list[GeneratedPolicy] = []
    for level in level_registry().order:
        policies += level_policies(level, matrix.rules_for(level))
    return policies


# --- Workspace sources ------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class WorkspaceSources:
    workspace_id: str
    gateway: GatewayPolicy | None
    model_policy: Mapping[str, Any] | None
    # Stricter-only classification overrides (``data_policy.overrides``).
    classification_overrides: Mapping[str, Any] | None = None


_OVERRIDE_ACTIONS: dict[str, tuple[str, ...]] = {
    "seat_allowed": (ACTION_USE_SEAT,),
    "requires_governed_routing": (ACTION_USE_SEAT,),
    "reranker_allowed": (ACTION_USE_RERANKER,),
    "remote_embeddings_allowed": (ACTION_USE_REMOTE_EMBEDDINGS,),
    "device_runs_allowed": (ACTION_RUN_ON_DEVICE,),
}


def workspace_classification_policies(workspace_id: str, overrides: Mapping[str, Any] | None) -> list[GeneratedPolicy]:
    if not overrides:
        return []
    prefix = f"workspace:{workspace_id}:classification"
    policies: list[GeneratedPolicy] = []
    for rule, actions in _OVERRIDE_ACTIONS.items():
        if rule in overrides and overrides[rule] == (rule == "requires_governed_routing"):
            policies.append(policy(f"{prefix}:{rule.replace('_', '-')}", FORBID, actions=list(actions),
                                   when=[_workspace(workspace_id)]))
    if overrides.get("log_masking_required") is True:
        policies.append(policy(f"{prefix}:log-masking-not-available", FORBID, actions=TOOL_ACTIONS,
                               when=[_workspace(workspace_id), "context.reads_logs"]))
    connectors = overrides.get("connectors")
    for family, access in sorted(connectors.items()) if isinstance(connectors, Mapping) else []:
        resource = f"resource in {entity(ENTITY_CONNECTOR_FAMILY, family)}"
        if access == ACCESS_NONE:
            policies.append(policy(f"{prefix}:connector:{family}:none", FORBID, actions=CONNECTOR_ACTIONS,
                                   resource=resource, when=[_workspace(workspace_id)]))
        elif access == ACCESS_READ:
            policies.append(policy(f"{prefix}:connector:{family}:read-only", FORBID, actions=[ACTION_WRITE_CONNECTOR],
                                   resource=resource, when=[_workspace(workspace_id)]))
    return policies


def _comment(text: str) -> str:
    # Notes may quote stored values; a comment ends at a newline, so none may survive.
    return "// " + "".join(char if char.isprintable() else " " for char in text)


def instance_baseline(matrix: ClassificationPolicy, workspaces: Sequence[WorkspaceSources]) -> str:
    sections = [
        _comment(f"Octryx baseline policy set - generated, do not edit. Schema {SCHEMA_VERSION}."),
        _comment(f"Classification matrix: {matrix.state}. Workspaces: {len(workspaces)}."),
        "",
        _comment("== platform =="),
        *[item.text + "\n" for item in platform_policies()],
    ]
    for level in level_registry().order:
        generated = level_policies(level, matrix.rules_for(level))
        sections.append(_comment(f"== classification {level} =="))
        sections.extend(item.text + "\n" for item in generated)
    for source in sorted(workspaces, key=lambda item: item.workspace_id):
        sections.append(_comment(f"== workspace {source.workspace_id} =="))
        sections.extend(item.text + "\n" for item in workspace_model_policies(source.workspace_id,
                                                                            source.model_policy))
        sections.extend(item.text + "\n" for item in workspace_device_policies(
            source.workspace_id, source.gateway.raw if source.gateway is not None else None))
        sections.extend(item.text + "\n" for item in workspace_classification_policies(
            source.workspace_id, source.classification_overrides))
        if source.gateway is None:
            sections.append(_comment("agent_gateway_policy is invalid: no gateway rules (the gateway refuses)"))
            continue
        translation = workspace_gateway_policies(source.workspace_id, source.gateway)
        sections.extend(_comment(note) for note in translation.notes)
        sections.extend(item.text + "\n" for item in translation.policies)
    return "\n".join(sections)


__all__ = [
    "CLIENT_TOOL_ACTIONS",
    "FAMILIES",
    "FAMILY_CONTENT",
    "FAMILY_DEVICE",
    "FAMILY_GATEWAY",
    "FAMILY_MODEL",
    "FAMILY_REMOTE",
    "FAMILY_SEAT",
    "FAMILY_TOOL",
    "SECRETS_POLICY_ID",
    "GatewayTranslation",
    "WorkspaceSources",
    "instance_baseline",
    "level_policies",
    "matrix_policies",
    "model_level_policies",
    "platform_policies",
    "remote_level_policies",
    "seat_level_policies",
    "tool_level_policies",
    "workspace_classification_policies",
    "workspace_gateway_policies",
    "workspace_model_policies",
]
