"""The vocabulary of content handling: actions, surfaces, reasons, shipped policy ids and platform scopes."""

from __future__ import annotations

from dataclasses import dataclass

ACTION_REFUSE = "refuse"
ACTION_MASK = "mask"
ACTION_REROUTE = "reroute"
ACTION_MASK_REROUTE = "mask_reroute"
ACTION_REPORT = "report"
ACTIONS: tuple[str, ...] = (ACTION_REFUSE, ACTION_MASK, ACTION_REROUTE, ACTION_MASK_REROUTE, ACTION_REPORT)
ACTION_NONE = "none"
ACTION_REVIEW = "review"
ACTION_DENY = "deny"
MASKING = frozenset({ACTION_MASK, ACTION_MASK_REROUTE})
REROUTING = frozenset({ACTION_REROUTE, ACTION_MASK_REROUTE})

SURFACE_PLATFORM = "platform"
SURFACE_GATEWAY = "gateway"
SURFACE_COMMANDS = "commands"

POLICY_PROMPT_INJECTION_REFUSED = "platform:prompt-injection-refused"
POLICY_UNSCANNED_WITHHELD = "platform:unscanned-content-withheld"
POLICY_UNREADABLE_REFUSED = "platform:unreadable-content-refused"
POLICY_SECRETS_NEVER_LEAVE = "platform:secrets-never-leave"
REASON_ROUTE_UNAVAILABLE = "content_route_unavailable"
REASON_HANDLING_UNAVAILABLE = "content_handling_unavailable"
REASON_HANDLING_SCOPE_MISSING = "content_handling_scope_missing"
REASON_GATEWAY_REFUSED = "content_handling_gateway_refused"
REASON_REROUTE_MASKED = "reroute_masked"
REASON_DEFERRED_TO_MODEL = "deferred_to_model_entrance"
REASON_COMMAND_REVIEW = "command_review"
REASON_COMMAND_DENIED = "command_denied"
REASON_PLATFORM_ONLY = "platform_calls_only"
REASON_OLDER_HISTORY_MASKED = "older_history_masked"


class ContentHandlingUnavailableError(RuntimeError):
    pass


class ContentHandlingScopeMissingError(RuntimeError):
    pass


#: Why a point has no Workspace by design: a chat session (or its turn's tool context) without one, a stored record
#: whose Workspace column is empty (Work Item, workflow run, CallAgent configuration), a knowledge retrieval without a
#: Workspace filter.
PLATFORM_SESSION_WITHOUT_WORKSPACE = "session_without_workspace"
PLATFORM_RECORD_WITHOUT_WORKSPACE = "record_without_workspace"
PLATFORM_RETRIEVAL_WITHOUT_WORKSPACE = "retrieval_without_workspace"
PLATFORM_SCOPE_REASONS = frozenset({PLATFORM_SESSION_WITHOUT_WORKSPACE, PLATFORM_RECORD_WITHOUT_WORKSPACE,
                                    PLATFORM_RETRIEVAL_WITHOUT_WORKSPACE})


@dataclass(frozen=True, slots=True)
class PlatformScope:
    reason: str

    def __post_init__(self) -> None:
        if self.reason not in PLATFORM_SCOPE_REASONS:
            raise ValueError(f"unknown platform scope reason: {self.reason!r}")


HandlingScope = str | PlatformScope


__all__ = [
    "ACTIONS",
    "ACTION_DENY",
    "ACTION_MASK",
    "ACTION_MASK_REROUTE",
    "ACTION_NONE",
    "ACTION_REFUSE",
    "ACTION_REPORT",
    "ACTION_REROUTE",
    "ACTION_REVIEW",
    "MASKING",
    "PLATFORM_RECORD_WITHOUT_WORKSPACE",
    "PLATFORM_RETRIEVAL_WITHOUT_WORKSPACE",
    "PLATFORM_SCOPE_REASONS",
    "PLATFORM_SESSION_WITHOUT_WORKSPACE",
    "POLICY_PROMPT_INJECTION_REFUSED",
    "POLICY_SECRETS_NEVER_LEAVE",
    "POLICY_UNREADABLE_REFUSED",
    "POLICY_UNSCANNED_WITHHELD",
    "REASON_COMMAND_DENIED",
    "REASON_COMMAND_REVIEW",
    "REASON_DEFERRED_TO_MODEL",
    "REASON_GATEWAY_REFUSED",
    "REASON_HANDLING_SCOPE_MISSING",
    "REASON_HANDLING_UNAVAILABLE",
    "REASON_OLDER_HISTORY_MASKED",
    "REASON_PLATFORM_ONLY",
    "REASON_REROUTE_MASKED",
    "REASON_ROUTE_UNAVAILABLE",
    "REROUTING",
    "SURFACE_COMMANDS",
    "SURFACE_GATEWAY",
    "SURFACE_PLATFORM",
    "ContentHandlingScopeMissingError",
    "ContentHandlingUnavailableError",
    "HandlingScope",
    "PlatformScope",
]
