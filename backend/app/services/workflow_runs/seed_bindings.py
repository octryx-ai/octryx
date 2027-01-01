"""Resolve only shipped templates. Stored versions never pass through this adapter."""

from typing import Any

from app.compatibility.work import TRIAGE_WORKFLOW_KEY
from app.connector_registry import provider_modules, providers


def _bindings() -> dict[str, str]:
    # All tools and actions in a family must refer to the same, unambiguous provider.
    owners: dict[str, set[str]] = {}
    values = {}
    for key, policy in provider_modules(point="tools.policy").items():
        entries = getattr(policy, "SEED_BINDINGS", {})
        if not entries:
            continue
        spec = providers()[key]
        tools = {name for _, name, _ in spec.tools}
        for role, target in entries.items():
            family = role.split(".", 1)[0]
            if target not in tools and not (spec.workflow_actions and target.startswith(key + ".")):
                raise ValueError(f"Foreign workflow seed binding for {key}: {role}")
            owners.setdefault(family, set()).add(key)
            values[role] = target
    return {f"$provider.{role}": target for role, target in values.items()
            if len(owners[role.split(".", 1)[0]]) == 1}


def bound_templates(templates: list[dict[str, Any]]) -> list[dict[str, Any]]:
    bindings = _bindings()
    for template in templates:
        if template["key"] == "ticket-intake-triage":
            template["key"] = TRIAGE_WORKFLOW_KEY
        for node in template.get("definition", {}).get("nodes", []):
            config = node.get("config") or {}
            for key in ("action", "tool"):
                if config.get(key) in bindings:
                    config[key] = bindings[config[key]]
            policy = config.get("tool_policy") or {}
            if "allowlist" in policy:
                # Missing roles remain unresolvable. The normal fitting pass removes optional steps,
                # refuses missing required steps and never widens a now-empty allowlist.
                policy["allowlist"] = [bindings.get(name, name) for name in policy["allowlist"]]
    return templates
