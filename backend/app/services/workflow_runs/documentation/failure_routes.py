"""The publish & prove publication failure routes."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from ..platform.dispatch import FAILED, ToolOutcome
from .target import PROVIDER_LABEL

PUBLISH_UNVERIFIED = "publish_unverified"
RECONCILE_INCOMPLETE = "reconcile_incomplete"
PAGE_CHANGED = "page_changed"
TARGET_DRIFT = "target_drift"
PROVIDER_UNAVAILABLE = "provider_unavailable"
PUBLICATION_STOPPED = "publication_stopped"
NEEDS_CONFIGURATION = "needs_configuration"

S1_CLASSES: tuple[str, ...] = (PUBLISH_UNVERIFIED, RECONCILE_INCOMPLETE, PAGE_CHANGED, TARGET_DRIFT,
                               PROVIDER_UNAVAILABLE, PUBLICATION_STOPPED, NEEDS_CONFIGURATION)

NODE_RESERVE = "reserve_publication"
NODE_CONFIRM = "confirm_publication"
NODE_PUBLISH = "publish_docs"

NEXT_PAUSE = "pause"
NEXT_RECONFIRM = "reconfirm"
NEXT_STOPPED = "stopped"
ROUTE_RECONFIRM = "reconfirm"


@dataclass(frozen=True, slots=True)
class S1Route:
    failure_class: str
    resumable: bool
    next: str
    node: str
    pause_reason: str | None
    ui_actions: tuple[str, ...]
    resume_event: str | None
    attempt_budget: int | None
    text: str

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["ui_actions"] = list(self.ui_actions)
        return data


S1_ROUTES: dict[str, S1Route] = {route.failure_class: route for route in (
    S1Route(PUBLISH_UNVERIFIED, True, NEXT_PAUSE, NODE_PUBLISH, "publish_unverified",
            ("retry_reconcile", "change", "abort"), "retry_action", 3,
            f"the publication may have reached {PROVIDER_LABEL} and could not be proven as the approved attempt"),
    S1Route(RECONCILE_INCOMPLETE, True, NEXT_PAUSE, NODE_PUBLISH, "reconcile_incomplete",
            ("retry_reconcile", "change", "abort"), "retry_action", 3,
            "the check for an earlier publication could not read everything it needs"),
    S1Route(PAGE_CHANGED, True, NEXT_RECONFIRM, NODE_RESERVE, None,
            ("review_new_version",), "publication_confirmed", None,
            f"the page changed in {PROVIDER_LABEL}; confirm the publication on its current version"),
    S1Route(TARGET_DRIFT, True, NEXT_RECONFIRM, NODE_RESERVE, None,
            ("review_new_target",), "publication_confirmed", None,
            "the publication target changed after the confirmation; confirm it again"),
    S1Route(PROVIDER_UNAVAILABLE, True, NEXT_PAUSE, NODE_PUBLISH, "action_failed",
            ("retry_action", "change_plan", "abort"), "retry_action", 3,
            f"{PROVIDER_LABEL} did not answer; nothing unproven was written"),
    S1Route(PUBLICATION_STOPPED, False, NEXT_STOPPED, NODE_PUBLISH, None, (), None, None,
            "the run was stopped or the publication is no longer the confirmed decision"),
    S1Route(NEEDS_CONFIGURATION, True, NEXT_PAUSE, NODE_RESERVE, "needs_configuration",
            ("retry_action", "abort"), "retry_action", None,
            "the documentation target is not configured for publication"),
)}


def route_for(failure_class: str) -> S1Route | None:
    return S1_ROUTES.get(failure_class)


def s1_failure(failure_class: str, reason: str, **detail: Any) -> ToolOutcome:
    route = route_for(failure_class)
    result: dict[str, Any] = {"s1_failure": {"class": failure_class, **(route.to_dict() if route else {})},
                              **detail}
    if route is not None and route.next == NEXT_RECONFIRM:
        result["route"] = ROUTE_RECONFIRM
        result.setdefault("reasons", [reason])
    return ToolOutcome(FAILED, result, reason[:500], failure_class=failure_class)


__all__ = [
    "NEEDS_CONFIGURATION",
    "NODE_CONFIRM",
    "NODE_PUBLISH",
    "NODE_RESERVE",
    "PAGE_CHANGED",
    "PROVIDER_UNAVAILABLE",
    "PUBLICATION_STOPPED",
    "PUBLISH_UNVERIFIED",
    "RECONCILE_INCOMPLETE",
    "S1_CLASSES",
    "S1_ROUTES",
    "TARGET_DRIFT",
    "S1Route",
    "route_for",
    "s1_failure",
]
