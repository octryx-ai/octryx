"""Translate gateway command and path rules for the compiler and live admission."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.services.agent_gateway.policy_keys import (
    RULE_COMMAND_ARGUMENT_DENIED,
    RULE_COMMAND_PREFIX_DENIED,
    RULE_COMMAND_REQUIRES_ARGUMENT,
    RULE_PATH_DENIED,
)

from ..agent_gateway.policy import GatewayPolicy
from ..policy_evaluation.cedar_text import GeneratedPolicy, entity, glob_to_like, literal, policy, string_set
from ..policy_evaluation.schema import (
    ACTION_READ_PATH,
    ACTION_RUN_COMMAND,
    ACTION_WRITE_PATH,
    ENTITY_WORKSPACE,
    POINT_CLIENT,
    POINT_GATEWAY,
)

FORBID = "forbid"
PERMIT = "permit"
CLIENT_TOOL_ACTIONS = (ACTION_RUN_COMMAND, ACTION_READ_PATH, ACTION_WRITE_PATH)
PATH_ACTIONS = (ACTION_READ_PATH, ACTION_WRITE_PATH)
APPROXIMATE_ANNOTATION = "translation"
APPROXIMATE_VALUE = "approximate"

_CLIENT_PATH_TOOLS = ("Read", "Edit", "Write", "MultiEdit", "NotebookEdit")

def _workspace(workspace_id: str) -> str:
    return f"context.workspace == {entity(ENTITY_WORKSPACE, workspace_id)}"


def platform_gateway_policy() -> GeneratedPolicy:
    return policy("platform:client-tool-permit", PERMIT, actions=CLIENT_TOOL_ACTIONS)


@dataclass(frozen=True, slots=True)
class GatewayTranslation:
    policies: list[GeneratedPolicy] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def _command_rule(prefix: str, scope: list[str], rule: Any) -> GeneratedPolicy:
    tokens = " ".join(rule.tokens)
    conditions = [*scope, f"resource.prefixes.contains({literal(tokens)})"]
    if rule.kind == RULE_COMMAND_REQUIRES_ARGUMENT:
        conditions.append(f"!resource.arguments.contains({literal(rule.argument)})")
    elif rule.kind == RULE_COMMAND_ARGUMENT_DENIED:
        conditions.append(f"resource.arguments.contains({literal(rule.argument)})")
    return policy(f"{prefix}:tool-rule:{rule.id}", FORBID, actions=[ACTION_RUN_COMMAND], when=conditions)


def _path_rule(prefix: str, scope: list[str], rule: Any) -> tuple[GeneratedPolicy, bool]:
    pattern = glob_to_like(rule.glob)
    return policy(
        f"{prefix}:tool-rule:{rule.id}", FORBID, actions=PATH_ACTIONS,
        when=[*scope, f"{string_set(sorted(rule.tools))}.contains(context.tool)", f"resource.path like {pattern.text}"],
        annotations=[(APPROXIMATE_ANNOTATION, APPROXIMATE_VALUE)] if pattern.approximate else [],
    ), pattern.approximate


def _client_permission(prefix: str, scope: list[str], index: int, entry: str) -> GeneratedPolicy | None:
    tool, _, rest = entry.partition("(")
    if not rest.endswith(")"):
        return None
    argument = rest[:-1]
    annotations = [("client_permission", entry), (APPROXIMATE_ANNOTATION, APPROXIMATE_VALUE)]
    policy_id = f"{prefix}:client-deny:{index}"
    if tool == "Bash":
        if argument.endswith(":*"):
            tokens = " ".join(argument[:-2].split())
            if not tokens:
                return None
            condition = f"resource.prefixes.contains({literal(tokens)})"
        else:
            condition = f"resource.line == {literal(argument)}"
        return policy(policy_id, FORBID, actions=[ACTION_RUN_COMMAND], when=[*scope, condition],
                      annotations=annotations)
    if tool in _CLIENT_PATH_TOOLS and argument:
        return policy(policy_id, FORBID, actions=PATH_ACTIONS,
                      when=[*scope, f"context.tool == {literal(tool)}",
                            f"resource.path like {glob_to_like(argument).text}"],
                      annotations=annotations)
    return None


def workspace_gateway_policies(workspace_id: str, gateway: GatewayPolicy) -> GatewayTranslation:
    prefix = f"workspace:{workspace_id}"
    gateway_scope = [_workspace(workspace_id), f"context.point == {literal(POINT_GATEWAY)}"]
    translation = GatewayTranslation()
    command_rules = False
    for rule in gateway.tool_rules:
        if rule.kind in (RULE_COMMAND_PREFIX_DENIED, RULE_COMMAND_REQUIRES_ARGUMENT, RULE_COMMAND_ARGUMENT_DENIED):
            command_rules = True
            translation.policies.append(_command_rule(prefix, gateway_scope, rule))
        elif rule.kind == RULE_PATH_DENIED:
            generated, approximate = _path_rule(prefix, gateway_scope, rule)
            translation.policies.append(generated)
            if approximate:
                translation.notes.append(f"tool rule {rule.id}: glob widened to a Cedar like pattern")
    if command_rules:
        translation.policies.append(policy(f"{prefix}:command-unparseable", FORBID, actions=[ACTION_RUN_COMMAND],
                                           when=[*gateway_scope, "!resource.parseable"]))
    client_scope = [_workspace(workspace_id), f"context.point == {literal(POINT_CLIENT)}"]
    for index, entry in enumerate(gateway.deny_permissions, start=1):
        generated = _client_permission(prefix, client_scope, index, entry)
        if generated is None:
            translation.notes.append(f"client deny {index} kept by the client only: {entry}")
        else:
            translation.policies.append(generated)
    for index, entry in enumerate(gateway.ask_permissions, start=1):
        translation.notes.append(f"client ask {index} (a client prompt, not a Cedar decision): {entry}")
    return translation
