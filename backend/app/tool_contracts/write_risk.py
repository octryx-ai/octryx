"""Closed tables of tool definitions whose canonical risk is ``write``."""

from __future__ import annotations

# Connector-owned external writes: ``deliver`` by owner type, and each needs an exact-name ``high_risk_grants`` entry.
from . import provider_modules

CONNECTOR_WRITE_DEFINITION_NAMES = frozenset(
    name
    for policy in provider_modules("policy", point="tools.policy").values()
    for name in getattr(policy, "WRITES", ())
)


BROWSER_READ_DEFINITION_NAMES = frozenset(
    {
        "browser_close",
        "browser_open_url",
        "browser_snapshot",
        "browser_take_screenshot",
    }
)

# Page interactions can change remote state on an external site (a click submits a form): an external write.
BROWSER_WRITE_DEFINITION_NAMES = frozenset(
    {
        "browser_click",
        "browser_press",
        "browser_type",
    }
)

# Outbound messages always require approval for their exact parameters.
OUTBOUND_MESSAGE_DEFINITION_NAMES = frozenset(
    {
        "ask_reporter_via_teams",
    }
)

# External writes require the deliver capability.
BUILT_IN_EXTERNAL_WRITE_DEFINITION_NAMES = frozenset(
    {
        *BROWSER_WRITE_DEFINITION_NAMES,
        *OUTBOUND_MESSAGE_DEFINITION_NAMES,
    }
)

# Directory administration changes platform users and needs a high-risk grant.
PLATFORM_ADMIN_WRITE_DEFINITION_NAMES = frozenset(
    {
        "sync_users",
        "user_provisioning",
    }
)

# Built-in-owned writes that stay inside the platform or the session workspace.
BUILT_IN_INTERNAL_WRITE_DEFINITION_NAMES = frozenset(
    {
        "apply_patch_workspace",
        "bootstrap_workspace_repository",
        "cancel_runtime_process",
        # Git worktrees, commits and merges in the workflow run's working copy.
        "edit_workspace_file",
        # Writes the session's episode as a Workspace Knowledge source revision (needs ``change``).
        "knowledge_episode_summary",
        "memory_remember",
        "multi_edit_workspace_file",
        "run_cli_command",
        "run_saved_python_script",
        "save_python_script",
        "start_runtime_process",
        "work_item_create",
        "work_item_link_session",
        "work_item_note",
        # The client's work-item lifecycle in the chat: platform-owned state.
        "change_plan_decide",
        "change_plan_generate",
        "change_units_plan",
        "coding_agent_start",
        "work_item_redeclare",
        "work_item_transition",
        # Coordination between agents, the chat as its own agent: platform-owned state.
        "board_ack",
        "board_post",
        "work_item_claim",
        "work_item_handoff_write",
        "work_item_release",
        "work_item_takeover_request",
        # The client's run steering in the chat: the run's own rules decide; confirmed per call.
        "workflow_action_request",
        "workflow_decide",
        "workflow_select",
        # Rating an answer like the chat's thumbs: session feedback, platform state.
        "knowledge_feedback",
        "write_workspace_file",
        # Child sessions of this session on the server runner pool: platform state, each child governed on its own.
        "start_child_sessions",
        "cancel_child_sessions",
        # Engineering Knowledge Pack drafts: pack, item and source rows plus archived evidence; review publishes them.
        "build_engineering_knowledge_pack",
        "pack_draft_add_item",
        "pack_draft_create",
        "pack_draft_finalize",
        # Creates design trace links in the project.
        "run_design_trace_sync_workflow",
        # Records the snapshot on the session; adds a branch and a worktree to the repository.
        "snapshot_create",
        "worktree_create",
    }
)

WRITE_RISK_DEFINITION_NAMES = frozenset(
    {
        *CONNECTOR_WRITE_DEFINITION_NAMES,
        *BUILT_IN_EXTERNAL_WRITE_DEFINITION_NAMES,
        *PLATFORM_ADMIN_WRITE_DEFINITION_NAMES,
        *BUILT_IN_INTERNAL_WRITE_DEFINITION_NAMES,
    }
)

__all__ = [
    "BROWSER_READ_DEFINITION_NAMES",
    "BROWSER_WRITE_DEFINITION_NAMES",
    "BUILT_IN_EXTERNAL_WRITE_DEFINITION_NAMES",
    "BUILT_IN_INTERNAL_WRITE_DEFINITION_NAMES",
    "CONNECTOR_WRITE_DEFINITION_NAMES",
    "OUTBOUND_MESSAGE_DEFINITION_NAMES",
    "PLATFORM_ADMIN_WRITE_DEFINITION_NAMES",
    "WRITE_RISK_DEFINITION_NAMES",
]
