"""The one resolution point of sensitive-content handling: per content kind, which action applies where."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from ..content_detection.vocabulary import (
    DETECTOR_CREDENTIAL_ASSIGNMENT,
    DETECTOR_EMAIL,
    DETECTOR_IBAN,
    DETECTOR_INTERNAL_IP,
    DETECTOR_LOCATION,
    DETECTOR_PERSON_NAME,
    DETECTOR_PHONE,
    DETECTOR_SECRETS,
)
from .record_types import HandlingRecord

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
RECORD_KIND = "content_handling"
AUDIT_ACTION = "content_handling.changed"
AUDIT_RESOURCE = "workspace_content_handling"


@dataclass(frozen=True, slots=True)
class ContentKind:
    kind: str
    label: str
    commands: bool = False
    # A coding agent's request body is mostly code: named-entity detection there is slow and reads identifiers as names.
    gateway: bool = True


KINDS: tuple[ContentKind, ...] = (
    ContentKind(DETECTOR_SECRETS, "Credentials (keys, tokens, private keys)", commands=True),
    ContentKind(DETECTOR_CREDENTIAL_ASSIGNMENT, "Credential assignments (password = …)", commands=True),
    ContentKind(DETECTOR_EMAIL, "Email addresses"),
    ContentKind(DETECTOR_INTERNAL_IP, "Internal IP addresses", commands=True),
    ContentKind(DETECTOR_IBAN, "IBANs"),
    ContentKind(DETECTOR_PHONE, "Phone numbers"),
    ContentKind(DETECTOR_PERSON_NAME, "Person names (named-entity recognition)", gateway=False),
    ContentKind(DETECTOR_LOCATION, "Places and addresses (named-entity recognition)", gateway=False),
)
KIND_IDS: frozenset[str] = frozenset(item.kind for item in KINDS)
COMMAND_KINDS: frozenset[str] = frozenset(item.kind for item in KINDS if item.commands)
GATEWAY_KINDS: frozenset[str] = frozenset(item.kind for item in KINDS if item.gateway)

#: The platform's own model calls and the external coding agents' gateway share one setting. Their defaults differ
#: only in email: in code it is real data (git authors, package metadata, fixtures), so a coding agent gets it as is.
_MODEL_DEFAULTS: Mapping[str, str] = {DETECTOR_SECRETS: ACTION_MASK, DETECTOR_CREDENTIAL_ASSIGNMENT: ACTION_MASK,
                                      DETECTOR_EMAIL: ACTION_MASK, DETECTOR_INTERNAL_IP: ACTION_REPORT}
SHIPPED_DEFAULTS: Mapping[str, Mapping[str, str]] = {
    SURFACE_PLATFORM: _MODEL_DEFAULTS,
    SURFACE_GATEWAY: {**_MODEL_DEFAULTS, DETECTOR_EMAIL: ACTION_REPORT},
    SURFACE_COMMANDS: {kind: ACTION_REVIEW for kind in COMMAND_KINDS},
}
#: The shipped policy id of a default (what records and notices name); a Workspace setting gets its own id.
_SHIPPED_POLICY: Mapping[tuple[str, str], str] = {
    (DETECTOR_SECRETS, ACTION_MASK): "platform:credentials-masked",
    (DETECTOR_CREDENTIAL_ASSIGNMENT, ACTION_MASK): "platform:credentials-masked",
    (DETECTOR_EMAIL, ACTION_MASK): "platform:email-masked",
    (DETECTOR_INTERNAL_IP, ACTION_REPORT): "platform:internal-ip-reported",
    (DETECTOR_EMAIL, ACTION_REPORT): "platform:email-reported",
    **{(kind, ACTION_REVIEW): "platform:credentials-masked" for kind in (DETECTOR_SECRETS,
                                                                       DETECTOR_CREDENTIAL_ASSIGNMENT)},
    (DETECTOR_INTERNAL_IP, ACTION_REVIEW): "platform:internal-ip-reported",
}

#: The enforcement points (their table: ``handling_points.POINTS``).
POINT_MODEL_CALL = "model_call"
POINT_MODEL_CALL_DIRECT = "model_call_direct"
POINT_MODEL_OUTPUT = "model_output"
POINT_TOOL_RESULTS = "tool_results"
POINT_GATEWAY_MESSAGES = "gateway_messages"
POINT_GATEWAY_RESPONSES = "gateway_responses"
POINT_CODEX_SEAT = "codex_seat"
POINT_COMMANDS = "commands"


@dataclass(frozen=True, slots=True)
class KindHandling:
    kind: str
    action: str
    is_default: bool

    @property
    def policy_id(self) -> str:
        shipped = _SHIPPED_POLICY.get((self.kind, self.action)) if self.is_default else None
        return shipped or f"workspace:content-handling:{self.kind}:{self.action}"


@dataclass(frozen=True, slots=True)
class HandlingPlan:
    surface: str
    items: tuple[KindHandling, ...]
    governance_alias: str | None
    ner_languages: tuple[str, ...] = ()

    def get(self, kind: str) -> KindHandling:
        return next(item for item in self.items if item.kind == kind)

    def action(self, kind: str) -> str:
        return self.get(kind).action

    def kinds(self, *actions: str) -> frozenset[str]:
        return frozenset(item.kind for item in self.items if item.action in actions)

    @property
    def acting(self) -> frozenset[str]:
        return frozenset(item.kind for item in self.items if item.action != ACTION_NONE)

    def policies(self, detected: Iterable[str], *actions: str) -> tuple[str, ...]:
        found = set(detected)
        ids: list[str] = []
        for item in self.items:
            if item.kind in found and item.action in actions and item.policy_id not in ids:
                ids.append(item.policy_id)
        return tuple(ids)

    def record(self, detected: Iterable[str]) -> HandlingRecord | None:
        found = {item.kind for item in self.items if item.kind in set(detected) and item.action != ACTION_NONE}
        return self.record_of(found) if found else None

    def record_of(self, kinds: Iterable[str]) -> HandlingRecord:
        found = [item for item in self.items if item.kind in set(kinds)]
        return {"kind": RECORD_KIND, "surface": self.surface,
                "applied": {item.kind: item.action for item in found},
                "informational": [item.kind for item in found if item.action == ACTION_REPORT],
                "workspace_setting": [item.kind for item in found if not item.is_default]}


Settings = Mapping[str, str]


def _applies(surface: str, info: ContentKind, action: str) -> bool:
    if surface == SURFACE_COMMANDS:
        return info.commands
    return surface != SURFACE_GATEWAY or info.gateway


def plan_for(settings: Settings, surface: str, governance_alias: str | None = None,
             ner_languages: tuple[str, ...] = ()) -> HandlingPlan:
    defaults = SHIPPED_DEFAULTS[surface]
    items = []
    for info in KINDS:
        if info.kind in settings and _applies(surface, info, settings[info.kind]):
            items.append(KindHandling(info.kind, settings[info.kind], False))
        else:
            items.append(KindHandling(info.kind, defaults.get(info.kind, ACTION_NONE), True))
    return HandlingPlan(surface, tuple(items), governance_alias, ner_languages)


def shipped_plan(surface: str) -> HandlingPlan:
    return plan_for({}, surface)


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
    "AUDIT_ACTION",
    "AUDIT_RESOURCE",
    "ACTIONS",
    "ACTION_DENY",
    "ACTION_MASK",
    "ACTION_MASK_REROUTE",
    "ACTION_NONE",
    "ACTION_REFUSE",
    "ACTION_REPORT",
    "ACTION_REROUTE",
    "ACTION_REVIEW",
    "COMMAND_KINDS",
    "GATEWAY_KINDS",
    "KINDS",
    "KIND_IDS",
    "MASKING",
    "POINT_CODEX_SEAT",
    "POINT_COMMANDS",
    "POINT_GATEWAY_MESSAGES",
    "POINT_GATEWAY_RESPONSES",
    "POINT_MODEL_CALL",
    "POINT_MODEL_CALL_DIRECT",
    "POINT_MODEL_OUTPUT",
    "POINT_TOOL_RESULTS",
    "POLICY_PROMPT_INJECTION_REFUSED",
    "POLICY_SECRETS_NEVER_LEAVE",
    "POLICY_UNREADABLE_REFUSED",
    "POLICY_UNSCANNED_WITHHELD",
    "PLATFORM_RECORD_WITHOUT_WORKSPACE",
    "PLATFORM_RETRIEVAL_WITHOUT_WORKSPACE",
    "PLATFORM_SCOPE_REASONS",
    "PLATFORM_SESSION_WITHOUT_WORKSPACE",
    "REASON_COMMAND_DENIED",
    "REASON_COMMAND_REVIEW",
    "REASON_DEFERRED_TO_MODEL",
    "REASON_GATEWAY_REFUSED",
    "REASON_HANDLING_SCOPE_MISSING",
    "REASON_REROUTE_MASKED",
    "REASON_HANDLING_UNAVAILABLE",
    "REASON_OLDER_HISTORY_MASKED",
    "REASON_PLATFORM_ONLY",
    "REASON_ROUTE_UNAVAILABLE",
    "REROUTING",
    "SHIPPED_DEFAULTS",
    "SURFACE_COMMANDS",
    "SURFACE_GATEWAY",
    "SURFACE_PLATFORM",
    "ContentHandlingScopeMissingError",
    "ContentHandlingUnavailableError",
    "ContentKind",
    "HandlingPlan",
    "HandlingScope",
    "KindHandling",
    "PlatformScope",
    "plan_for",
    "shipped_plan",
]
