"""The seed functions and roles as shipped."""
from __future__ import annotations

from typing import NamedTuple


class SeedFunction(NamedTuple):
    key: str
    name: str
    description: str
    tools: tuple[str, ...]


class SeedRole(NamedTuple):
    key: str
    name: str
    description: str
    functions: tuple[str, ...]


READ, WORK_ITEMS, DELIVERY, STEER_RUNS = "read", "work_items", "delivery", "steer_runs"
APPROVE_TOOLS, DECIDE_AS_PO = "approve_tools", "decide_as_po"
WORKSPACE_SETTINGS, ASSIGN_ROLES, GLOBAL_SETTINGS = "workspace_settings", "assign_roles", "global_settings"
CODE_CHECKPOINTS, KNOWLEDGE_PACK_DRAFTS = "code_checkpoints", "knowledge_pack_drafts"
DESIGN_TRACE_SYNC = "design_trace_sync"

SEED_FUNCTIONS: tuple[SeedFunction, ...] = (
    SeedFunction(READ, "Chat & knowledge", "Every read tool, the chat's tool search, personal memory and knowledge "
                 "feedback, and the client's own session bookkeeping.",
                 ("risk:read", "tool_search", "memory_remember", "knowledge_feedback", "session_ingest",
                  "episode_summary", "approval_request")),
    SeedFunction(WORK_ITEMS, "Work items", "Create, note, move, claim and hand over work items; the agent board.",
                 ("work_item_*", "board_*")),
    SeedFunction(DELIVERY, "Delivery", "Connector writes: tickets, pages, issues, pull requests and branches, "
                 "through the connections the role is granted.", ("connector:*:write",)),
    SeedFunction(STEER_RUNS, "Start runs", "Start, continue and steer workflow runs and coding agents.",
                 ("workflow_*", "start_workflow", "select_workflow", "coding_agent_start", "work_item_analyze",
                  "work_item_analysis_submit")),
    SeedFunction(APPROVE_TOOLS, "Approve tools", "Answer the tool approvals of runs.", ("approval_*",)),
    SeedFunction(DECIDE_AS_PO, "Decide as product owner", "Answer readiness, interview, review and ship "
                 "decisions of workflow runs. The product-owner gate checks this function, never a role name.",
                 ("change_plan_decide", "workflow_decide")),
    SeedFunction(WORKSPACE_SETTINGS, "Workspace settings", "Change this Workspace's settings.", ()),
    SeedFunction(ASSIGN_ROLES, "Assign roles", "Assign roles in this Workspace and turn role-based tools on or off.",
                 ()),
    SeedFunction(GLOBAL_SETTINGS, "Global settings", "Platform administration tools.", ("risk:admin",)),
    SeedFunction(CODE_CHECKPOINTS, "Code checkpoints", "Save a snapshot of the working copy and create an isolated "
                 "worktree.", ("snapshot_create", "worktree_create")),
    SeedFunction(KNOWLEDGE_PACK_DRAFTS, "Knowledge pack drafts", "Build and edit Engineering Knowledge Pack drafts; "
                 "a review publishes them.", ("build_engineering_knowledge_pack", "pack_draft_create",
                                              "pack_draft_add_item", "pack_draft_finalize")),
    SeedFunction(DESIGN_TRACE_SYNC, "Design trace sync", "Run the Workspace's design trace sync workflows.",
                 ("run_design_trace_sync_workflow",)),
)

#: Functions newer than the catalog of the baseline migration; the platform start adds them to existing catalogs.
ADDED_FUNCTIONS = frozenset({CODE_CHECKPOINTS, KNOWLEDGE_PACK_DRAFTS, DESIGN_TRACE_SYNC})

_DEVELOPER = (READ, WORK_ITEMS, DELIVERY, STEER_RUNS, APPROVE_TOOLS)
_ENGINEERING_WRITES = (CODE_CHECKPOINTS, KNOWLEDGE_PACK_DRAFTS)

SEED_ROLES: tuple[SeedRole, ...] = (
    SeedRole("viewer", "Viewer", "Reads and chats; changes nothing.", (READ,)),
    SeedRole("engineer", "Developer", "Builds: work items, connector writes, runs.",
             (*_DEVELOPER, *_ENGINEERING_WRITES)),
    SeedRole("product_manager", "Product owner", "Developer rights plus the product owner's decisions.",
             (*_DEVELOPER, DECIDE_AS_PO)),
    SeedRole("workspace_admin", "Workspace admin", "Everything in the Workspace, including roles and settings.",
             (*_DEVELOPER, DECIDE_AS_PO, WORKSPACE_SETTINGS, ASSIGN_ROLES, *_ENGINEERING_WRITES, DESIGN_TRACE_SYNC)),
    SeedRole("sre", "SRE", "Operations: work items, connector writes, runs.", _DEVELOPER),
    SeedRole("incident_lead", "Incident lead", "Leads incidents: work items, connector writes, runs.", _DEVELOPER),
    SeedRole("support_agent", "Support agent", "Reads and works on work items.", (READ, WORK_ITEMS)),
    SeedRole("agile_lead", "Agile lead", "Work items and runs.", (READ, WORK_ITEMS, STEER_RUNS)),
    SeedRole("doc_owner", "Documentation owner", "Work items and documentation writes.",
             (READ, WORK_ITEMS, DELIVERY)),
)

__all__ = ["ADDED_FUNCTIONS", "ASSIGN_ROLES", "DECIDE_AS_PO", "READ", "SEED_FUNCTIONS", "SEED_ROLES",
           "SeedFunction", "SeedRole", "WORKSPACE_SETTINGS"]
