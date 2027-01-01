"""Wire workflow adapters once per runtime, after selecting the host."""

from types import MappingProxyType

from .services.workflow_run_contracts.actions import WorkflowActions


def build_workflow_actions() -> WorkflowActions:
    from .services.mcp_parity_dispatch import SESSION_RUN_TOOLS
    from .services.pr_review_bot.actions import HANDLERS
    from .tools import registry, registry_governance

    return WorkflowActions(registry, registry_governance, MappingProxyType(dict(HANDLERS)), SESSION_RUN_TOOLS)
