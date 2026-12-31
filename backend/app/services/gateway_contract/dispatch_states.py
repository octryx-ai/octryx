"""The states and reasons a Workspace admission answers with, for every owner that dispatches a model call."""

from __future__ import annotations

DISPATCH_STATE_ALLOWED = "allowed"
DISPATCH_STATE_DENIED = "denied"
DISPATCH_STATE_NEEDS_CONFIGURATION = "needs_configuration"

# No Workspace was named at all: a configuration gap an operator can act on, not a policy decision.
REASON_CONTEXT_MISSING = "project_context_missing"
REASON_CONTEXT_UNRESOLVABLE = "project_context_unresolvable"
# A Workspace was named outside the actor's authorized scope.
REASON_CONTEXT_NOT_AUTHORIZED = "project_context_not_authorized"

__all__ = [
    "DISPATCH_STATE_ALLOWED",
    "DISPATCH_STATE_DENIED",
    "DISPATCH_STATE_NEEDS_CONFIGURATION",
    "REASON_CONTEXT_MISSING",
    "REASON_CONTEXT_NOT_AUTHORIZED",
    "REASON_CONTEXT_UNRESOLVABLE",
]
