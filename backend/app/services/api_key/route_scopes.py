"""The scope an API key needs on each route that accepts one. A route the table does not classify refuses keys."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

ANY_KEY: Final = "any_key"  # a signed-in key, whatever its scopes
NO_KEY: Final = "no_key"  # people only: devices, phones, approvals, key and account management
READ_METHODS: Final = frozenset({"GET", "HEAD", "OPTIONS"})


@dataclass(frozen=True)
class RouteScopes:
    read: str
    write: str = NO_KEY


ADMIN = RouteScopes("admin", "admin")
PEOPLE_ONLY = RouteScopes(NO_KEY)
SESSIONS = RouteScopes("sessions:read", "sessions:write")
WORKFLOWS = RouteScopes("workflow:read", "workflow:write")
WORKFLOW_RUNS = RouteScopes("workflow:read", "workflow:execute")
WORKSPACE = RouteScopes("project:read", "project:write")
KNOWLEDGE = RouteScopes("knowledge:read", "knowledge:write")
CONNECTORS = RouteScopes("connectors:read", "connectors:write")
SOURCE_CONTROL = RouteScopes("source_control:read", "source_control:write")
GENERAL = RouteScopes("read", "write")

# Longest prefix wins; ``{}`` stands for any one path parameter.
PREFIX_SCOPES: Final[dict[str, RouteScopes]] = {
    "/admin": ADMIN,
    "/api/v1/admin": ADMIN,
    "/api/v1/agent-board": PEOPLE_ONLY,
    "/api/v1/agent-chains": WORKFLOWS,
    "/api/v1/agent-definitions": WORKFLOWS,
    "/api/v1/agent-gateway": PEOPLE_ONLY,
    "/api/v1/analytics": RouteScopes("read"),
    "/api/v1/api-keys": RouteScopes("api_keys:read", NO_KEY),
    "/api/v1/approvals": RouteScopes("sessions:read", NO_KEY),
    "/api/v1/attention": SESSIONS,
    "/api/v1/audit": ADMIN,
    "/api/v1/auth": ADMIN,
    "/api/v1/auth/me": RouteScopes(ANY_KEY, NO_KEY),
    "/api/v1/auth/whoami": RouteScopes(ANY_KEY),
    "/api/v1/call-agents": GENERAL,
    "/api/v1/canvas": SESSIONS,
    "/api/v1/channels": CONNECTORS,
    "/api/v1/clarifications": SESSIONS,
    "/api/v1/connector-watchers": CONNECTORS,
    "/api/v1/data": ADMIN,
    "/api/v1/device-jobs": PEOPLE_ONLY,
    "/api/v1/devices": PEOPLE_ONLY,
    "/api/v1/docs": RouteScopes(ANY_KEY),
    "/api/v1/effective-setup": RouteScopes("project:read"),
    "/api/v1/entities": GENERAL,
    "/api/v1/feature-flags": RouteScopes(ANY_KEY),
    "/api/v1/health": RouteScopes("read"),
    "/api/v1/flows": WORKFLOWS,
    "/api/v1/inbox": RouteScopes("sessions:read"),
    "/api/v1/instructions": GENERAL,
    "/api/v1/invocations": RouteScopes(ANY_KEY),
    "/api/v1/invitations": PEOPLE_ONLY,
    "/api/v1/mobile": PEOPLE_ONLY,
    "/api/v1/model-policies": RouteScopes("project:read", "admin"),
    "/api/v1/notifications": GENERAL,
    "/api/v1/observability": ADMIN,
    "/api/v1/openai": RouteScopes(ANY_KEY, ANY_KEY),
    "/api/v1/openapi.json": RouteScopes(ANY_KEY),
    "/api/v1/packages": RouteScopes("engineering_packs:read", "admin"),
    "/api/v1/personality": PEOPLE_ONLY,
    "/api/v1/phased-workflows": WORKFLOW_RUNS,
    # Signed by the plugin install (HMAC), never with a key; its secret is issued by a signed-in Workspace admin.
    "/api/v1/plugin-events": PEOPLE_ONLY,
    "/api/v1/plugins": RouteScopes("read", "admin"),
    "/api/v1/projects": WORKSPACE,
    "/api/v1/prompt-catalog": KNOWLEDGE,
    "/api/v1/providers": ADMIN,
    "/api/v1/reports": RouteScopes("read", "write"),
    "/api/v1/secure-work": RouteScopes("read", "work:manage"),
    "/api/v1/session-handovers": SESSIONS,
    "/api/v1/session-transcripts": RouteScopes("sessions:read"),
    "/api/v1/sessions": SESSIONS,
    "/api/v1/speakers": PEOPLE_ONLY,
    "/api/v1/stt": PEOPLE_ONLY,
    "/api/v1/tasks": RouteScopes("tasks:read", "tasks:trigger"),
    "/api/v1/team-flows": WORKFLOWS,
    "/api/v1/teams": GENERAL,
    "/api/v1/usage": RouteScopes("read"),
    "/api/v1/users": PEOPLE_ONLY,
    "/api/v1/webhooks": CONNECTORS,
    "/api/v1/work-roles": WORKSPACE,
    "/api/v1/workers": GENERAL,
    "/api/v1/workflow-checks": WORKFLOWS,
    "/api/v1/workflow-handoffs": WORKFLOW_RUNS,
    "/api/v1/workflow-runs": WORKFLOW_RUNS,
    "/api/v1/workflow-runs/limits": WORKFLOWS,
    "/api/v1/workflow-runs/triage-routing": WORKFLOWS,
    "/api/v1/workspaces/{}": WORKSPACE,
    "/api/v1/workspaces/{}/agent-gateway": PEOPLE_ONLY,
    "/api/v1/workspaces/{}/connections": CONNECTORS,
    "/api/v1/workspaces/{}/integration-catalog": PEOPLE_ONLY,
    "/api/v1/workspaces/{}/integrations": PEOPLE_ONLY,
    "/api/v1/workspaces/{}/invocations": RouteScopes(ANY_KEY, ANY_KEY),
    "/api/v1/workspaces/{}/knowledge": KNOWLEDGE,
    "/api/v1/workspaces/{}/repositories": SOURCE_CONTROL,
    "/api/v1/workspaces/{}/session-transcripts": RouteScopes("sessions:read"),
    "/api/v1/workspaces/{}/work": RouteScopes("read", "work:manage"),
    "/metrics": ADMIN,
}

def _segments(path: str) -> tuple[str, ...]:
    return tuple("{}" if part.startswith("{") and part.endswith("}") else part for part in path.strip("/").split("/"))


_PREFIXES: Final = sorted(((_segments(prefix), rule) for prefix, rule in PREFIX_SCOPES.items()),
                          key=lambda item: len(item[0]), reverse=True)


def route_rule(path: str) -> RouteScopes | None:
    segments = _segments(path)
    for prefix, rule in _PREFIXES:
        if segments[: len(prefix)] == prefix:
            return rule
    return None


def route_named_scopes() -> frozenset[str]:
    return frozenset(scope for rule in PREFIX_SCOPES.values() for scope in (rule.read, rule.write)
                     if scope not in (ANY_KEY, NO_KEY))


def required_scope(method: str, path: str) -> str | None:
    # This query uses a body for a batch of paths. Do not relax the scope for other repository operations.
    if method.upper() == "POST" and _segments(path) == _segments(
        "/api/v1/workspaces/{}/repositories/code-graph/change-impact"
    ):
        return SOURCE_CONTROL.read
    rule = route_rule(path)
    if rule is None:
        return None
    return rule.read if method.upper() in READ_METHODS else rule.write


__all__ = ["ANY_KEY", "NO_KEY", "PREFIX_SCOPES", "RouteScopes", "required_scope", "route_named_scopes", "route_rule"]
