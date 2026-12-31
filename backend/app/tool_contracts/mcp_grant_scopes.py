"""The OAuth grant scope of each workflow, work-status and platform tool, readable without loading a handler."""

from __future__ import annotations

WORKFLOW_READ = "workflow:read"
WORKFLOW_EXECUTE = "workflow:execute"
SESSIONS_READ = "sessions:read"

PLATFORM_TOOL_SCOPES: dict[str, str] = {
    "task_list": "tasks:read",
    "task_runs": "tasks:read",
    "approval_list": "read",
    "policy_effective": "read",
}

#: A phase's structured output on the session's run: A's Definition of Ready, B's test contract, C's reproduction,
#: E's incident hypothesis and the plans and results of the other phases.
PHASE_OUTPUT_TOOLS = frozenset({
    "submit_definition_of_ready", "submit_test_contract", "submit_reproduction", "submit_incident_hypothesis",
    "submit_feature_documentation", "submit_phase_result", "submit_work_plan", "submit_story_plan",
    "submit_spec_studio", "submit_change_plan",
})
RUN_TOOL_SCOPES: dict[str, str] = {
    "workflow_catalog": WORKFLOW_READ,
    "workflow_select": WORKFLOW_READ,
    "workflow_confirm": WORKFLOW_EXECUTE,
    "workflow_run_status": WORKFLOW_READ,
    "workflow_action_request": WORKFLOW_EXECUTE,
    "workflow_decide": WORKFLOW_EXECUTE,
    **dict.fromkeys(PHASE_OUTPUT_TOOLS, WORKFLOW_EXECUTE),
    "approval_get": SESSIONS_READ,
    "product_run_list": SESSIONS_READ,
}


def is_run_tool(tool_name: str) -> bool:
    # A ``workflow:`` scope marks the run's own tools, whose handlers judge the phase themselves.
    return RUN_TOOL_SCOPES.get(tool_name, "").startswith("workflow:")


__all__ = ["PHASE_OUTPUT_TOOLS", "PLATFORM_TOOL_SCOPES", "RUN_TOOL_SCOPES", "SESSIONS_READ", "WORKFLOW_EXECUTE",
           "WORKFLOW_READ", "is_run_tool"]
