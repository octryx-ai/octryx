"""Closed name sets that classify built-in tool definitions: change-only, plan, core, owner and risk."""

from __future__ import annotations

from .catalog import TOOL_NAMES_BY_DOMAIN
from .connector_ownership import INSTALLED_OWNERS
from .provider_metadata import policy_map
from .write_risk import WRITE_RISK_DEFINITION_NAMES

# Deliberately NOT change-only: `create_presentation` composes a deck into the
# session workspace from the template's own layouts and executes no
# model-authored code — the same posture as `create_diagram`. Its documentation
# workflows run in diagnosis mode, where change-only tools are not exposed at
# all. `build_presentation_script` stays change-only because it generates AND
# runs a Python script.
CHANGE_ONLY_DEFINITION_NAMES = frozenset(
    {
        *policy_map("CHANGE_ONLY"),
        "write_workspace_file",
        "http_request",
        "build_presentation_script",
        "build_word_template_script",
        "build_excel_template_script",
        "generate_repository_readmes",
        "create_office_document",
        "set_office_property",
        "add_office_element",
        "remove_office_element",
        "fill_office_template",
        "set_excel_cell",
        "create_excel_chart",
        "save_python_script",
        "edit_workspace_file",
        "multi_edit_workspace_file",
        "apply_patch_workspace",
        "todo_write",
        "snapshot_restore",
        "freeze_context",
        "release_context",
        "worktree_commit",
        "worktree_merge",
        "worktree_cleanup",
        "pack_draft_create",
        "pack_draft_add_item",
        "pack_draft_finalize",
        "admin_create_user",
        "admin_update_user",
        "admin_delete_user",
        "admin_create_role",
        "admin_assign_role",
        "admin_create_channel",
        "admin_update_channel",
        "admin_update_task",
        "admin_create_agent",
        "admin_update_agent",
        "aws_action_operation",
    }
)

PLAN_EXCLUDED_DEFINITION_NAMES = frozenset(
    {
        *CHANGE_ONLY_DEFINITION_NAMES,
        "ask_clarification",
        "bash",
        "run_cli_command",
        "start_runtime_process",
        "poll_runtime_process",
        "collect_runtime_process",
        "cancel_runtime_process",
        "run_kubectl",
        "run_saved_python_script",
        "snapshot_create",
        "worktree_create",
        "batch",
        # Workflow adoption drives execution-phase tool planning; the plan
        # agent must not enter workflows. `list_available_workflows` stays
        # visible everywhere (read-only registry listing).
        "start_workflow",
    }
)

PLAN_ONLY_DEFINITION_NAMES = frozenset({"plan_exit"})

# Tools that are always available directly — not lazy-discovered.
# Everything not in this set is a discoverable (long-tail) tool.
CORE_DEFINITION_NAMES = frozenset(
    {
        # Core skill + knowledge discovery
        "skill_search",
        "skill_get",
        "knowledge_retrieve",
        # Governed Workspace Evidence: citations carry the source link
        "knowledge_search",
        "knowledge_read",
        "knowledge_changes",
        "knowledge_code_impact",
        "memory_remember",
        "memory_recall",
        # Core workspace navigation
        "grep_workspace",
        "read_workspace_file",
        "list_workspace_directory",
        # Core execution
        "bash",
        "run_cli_command",
        # Core planning
        "plan_exit",
        # Core engineering knowledge
        "fetch_and_save_knowledge",
        "build_engineering_knowledge_pack",
        "get_engineering_knowledge_pack",
        "search_engineering_knowledge",
        "get_repository_patterns",
        "get_vulnerability_fix_knowledge",
        "get_pipeline_failure_patterns",
        "get_reviewer_expertise",
        # Core MCP bridge (lazy per-server, but tool is always available)
        "list_mcp_servers",
        "list_mcp_server_tools",
        "call_mcp_server_tool",
        # Core workflow-catalog selection (model-side explicit selection)
        "select_workflow",
        # Core tooling discovery (lazy discovery itself)
        "tool_search",
        "tool_schema_get",
        "instruction_get",
        # Core state + context
        "get_context_checkpoint",
        "set_context_checkpoint",
        "snapshot_create",
        "snapshot_restore",
        "freeze_context",
        "release_context",
        # Core planning / reasoning
        "reasoning",
        "continue_reasoning",
        "stop_reasoning",
        "get_reasoning_trace",
    }
)

CONNECTOR_PROVIDER_BY_TOOL = dict(INSTALLED_OWNERS)
INCIDENT_MANAGEMENT_DEFINITION_NAMES = frozenset(
    name for name, owner in INSTALLED_OWNERS.items() if owner == "incident_management"
)
CONNECTOR_DEFINITION_NAMES = frozenset(CONNECTOR_PROVIDER_BY_TOOL)
DATABASE_DEFINITION_NAMES = frozenset(TOOL_NAMES_BY_DOMAIN.get("database", ()))
MCP_DEFINITION_NAMES = frozenset(TOOL_NAMES_BY_DOMAIN.get("mcp", ()))
ADMIN_DEFINITION_NAMES = frozenset(TOOL_NAMES_BY_DOMAIN.get("admin", ()))
WORKSPACE_DEFINITION_NAMES = frozenset(TOOL_NAMES_BY_DOMAIN.get("workspace", ()))
GIT_DEFINITION_NAMES = frozenset(TOOL_NAMES_BY_DOMAIN.get("git", ()))
EXECUTION_DEFINITION_NAMES = frozenset(TOOL_NAMES_BY_DOMAIN.get("execution", ()))

# Write risk: the change-only workspace tools plus the closed tables in
# ``write_risk.py``. Everything else that is not admin or unknown resolves to read.
MUTATING_DEFINITION_NAMES = frozenset({*CHANGE_ONLY_DEFINITION_NAMES, *WRITE_RISK_DEFINITION_NAMES})


# The permission to invoke a tool and the effects of repeating it are independent.
EXECUTION_EFFECTS = {
    "bash": "command",
    "run_cli_command": "command",
    "start_runtime_process": "command",
    "batch": "delegated",
    "python_exec_code": "delegated",
    "run_design_trace_sync_workflow": "delegated",
    "start_workflow": "delegated",
    **policy_map("EFFECTS"),
}

__all__ = [
    "ADMIN_DEFINITION_NAMES",
    "CHANGE_ONLY_DEFINITION_NAMES",
    "CONNECTOR_DEFINITION_NAMES",
    "CONNECTOR_PROVIDER_BY_TOOL",
    "CORE_DEFINITION_NAMES",
    "DATABASE_DEFINITION_NAMES",
    "EXECUTION_DEFINITION_NAMES",
    "EXECUTION_EFFECTS",
    "GIT_DEFINITION_NAMES",
    "INCIDENT_MANAGEMENT_DEFINITION_NAMES",
    "MCP_DEFINITION_NAMES",
    "MUTATING_DEFINITION_NAMES",
    "PLAN_EXCLUDED_DEFINITION_NAMES",
    "PLAN_ONLY_DEFINITION_NAMES",
    "WORKSPACE_DEFINITION_NAMES",
]
