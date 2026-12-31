"""What an installed provider package adds to a run's source-control steps, in its optional ``workflow_scm`` module."""

from __future__ import annotations

from types import ModuleType

from app.connector_registry import provider_modules

from .availability import installed

COMPONENT = "workflow_scm"
STEPS = ("branch", "prepare", "push", "pr", "get_pr")
# No tool has this name: a step of a stored run whose provider was removed is refused where every tool call is.
NOT_INSTALLED_TOOL = "repository_provider_not_installed"


class StepTools(dict[str, dict[str, str]]):
    # Provider -> its step tools. Only installed providers are listed.

    def __missing__(self, provider: str) -> dict[str, str]:
        return dict.fromkeys(STEPS, NOT_INSTALLED_TOOL)


def step_tools() -> StepTools:
    return StepTools({key: module.TOOLS for key, module in provider_modules(COMPONENT, point="workflow.scm").items()})


def scm_provider(key: str) -> ModuleType | None:
    return provider_modules(COMPONENT, point="workflow.scm").get(key) if installed(key) else None


def repository_forms() -> list[str]:
    modules = provider_modules(COMPONENT, point="workflow.scm")
    return [module.REPOSITORY_FORM for key, module in modules.items() if installed(key)]


__all__ = ["NOT_INSTALLED_TOOL", "StepTools", "repository_forms", "scm_provider", "step_tools"]
