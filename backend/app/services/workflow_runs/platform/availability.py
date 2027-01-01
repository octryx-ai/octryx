"""Resolve action and watch capabilities from the installed workflow rules. Stored history stays readable."""

from __future__ import annotations

from types import ModuleType
from typing import Any

from app.connector_registry import provider_modules, providers

from ..documentation.s1_graph import FOLLOWUP_CREATE, FOLLOWUP_READBACK

TICKETS, PAGES, BUILD_SERVER, PR_COMMENTS = "tickets", "pages", "build_server", "pr_comments"


def installed(key: str) -> bool:
    return key in providers()


def _rules() -> list[ModuleType]:
    modules = provider_modules("workflow_rules", point="workflow.rules")
    rules = [modules[key] for key in providers() if key in modules]
    for field in ("CONDITIONS", "CONTEXT_KEYS"):
        names = [key for rule in rules for key in getattr(rule, field, ())]
        if len(names) != len(set(names)):
            raise ValueError(f"Ambiguous workflow contribution: {field}")
    return rules


def capability_installed(capability: str) -> bool:
    return any(capability in getattr(rules, "CAPABILITIES", ()) for rules in _rules())


def provider_conditions() -> dict[str, str]:
    return {condition: param for rules in _rules() for condition, param in getattr(rules, "CONDITIONS", {}).items()}


def condition_rules(condition: str) -> ModuleType | None:
    return next((rules for rules in _rules() if condition in getattr(rules, "CONDITIONS", {})), None)


def provider_run_context(config: dict[str, Any]) -> dict[str, Any]:
    context: dict[str, Any] = {}
    for rules in _rules():
        if hasattr(rules, "run_context"):
            values = rules.run_context(config)
            if not set(values) <= set(getattr(rules, "CONTEXT_KEYS", ())):
                raise ValueError("Undeclared workflow context key")
            context.update(values)
    return context


def inherited_run_context(context: dict[str, Any] | None) -> dict[str, Any]:
    keys = {key for rules in _rules() for key in getattr(rules, "CONTEXT_KEYS", ())}
    return {key: value for key, value in dict(context or {}).items() if key in keys}


def repository_provider_installed() -> bool:
    return any(spec.repository for spec in providers().values())


def _ci_installed() -> bool:
    return repository_provider_installed() or capability_installed(BUILD_SERVER)


def action_available(key: str) -> bool:
    if key in (FOLLOWUP_CREATE, FOLLOWUP_READBACK):
        return capability_installed(PAGES) and capability_installed(TICKETS)
    if key == "scm.comment":  # only where a comment can be looked up after a lost reply
        return capability_installed(PR_COMMENTS)
    if key == "ci.status":
        return _ci_installed()
    domain = key.partition(".")[0]
    if domain == "documentation":
        return capability_installed(PAGES)
    if domain == "deploy":
        return capability_installed(BUILD_SERVER)
    return domain not in ("scm", "pr_review") or repository_provider_installed()


def condition_available(condition: str) -> bool:
    from ..graph import WATCH_CONDITIONS

    if condition not in WATCH_CONDITIONS:
        return condition_rules(condition) is not None
    if condition == "ci.absent" or condition.startswith("pr."):
        return repository_provider_installed()
    return not condition.startswith("ci.") or _ci_installed()


__all__ = ["BUILD_SERVER", "PAGES", "PR_COMMENTS", "TICKETS", "action_available", "capability_installed",
           "condition_available", "condition_rules", "inherited_run_context", "installed", "provider_conditions",
           "provider_run_context", "repository_provider_installed"]
