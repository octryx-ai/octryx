"""The Workspace an MCP caller's connection names, and the fixed refusals every governed MCP tool answers with."""

from __future__ import annotations

from .mcp_governed_caller import McpCaller
from .run_admission.denials import WORKSPACE_REQUIRED

_MAX_WORKSPACE_REF_CHARS = 64

FAILURES: dict[str, dict[str, str]] = {
    "needs_configuration": {
        "state": "needs_configuration",
        "reason": WORKSPACE_REQUIRED,  # the one typed reason of every missing-Workspace refusal
        "error": (
            "No Workspace is set for this MCP connection. Bind the OAuth grant to one Workspace or set the "
            "X-Octryx-Workspace header in the MCP client configuration."
        ),
    },
    "not_found": {"state": "not_found", "error": "No Knowledge workspace is in scope for this session."},
    "scope_required": {"state": "denied", "error": "The OAuth grant lacks the scope this tool needs."},
    "tool_policy_denied": {
        "state": "denied",
        "reason": "tool_denied_by_project_policy",
        "error": "The Workspace tool policy does not allow this tool.",
    },
    "user_inactive": {"state": "denied", "error": "The MCP OAuth user is not active."},
}


def failure(reason: str) -> dict[str, str]:
    return dict(FAILURES[reason])


def resolve_mcp_workspace(caller: McpCaller) -> str | dict[str, str]:
    bound = tuple(dict.fromkeys(item for item in caller.bound_project_ids if item))
    requested = str(caller.workspace_header or "").strip()
    if requested:
        if len(requested) > _MAX_WORKSPACE_REF_CHARS or (bound and requested not in bound):
            # Outside the grant is indistinguishable from unknown.
            return failure("not_found")
        return requested
    if len(bound) == 1:
        return bound[0]
    return failure("needs_configuration")


__all__ = ["FAILURES", "failure", "resolve_mcp_workspace"]
