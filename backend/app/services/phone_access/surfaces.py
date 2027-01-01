"""What the Home Screen app may call with a phone's token."""

from __future__ import annotations

import re

# (method or "*", path pattern): what the Home Screen app calls. Everything else refuses a phone's token.
PHONE_SURFACES: tuple[tuple[str, re.Pattern[str]], ...] = tuple((method, re.compile(pattern)) for method, pattern in (
    ("POST", r"^/api/v1/mobile/(session|logout)$"),
    ("GET", r"^/api/v1/mobile/(devices|usage|sessions|push|local-sessions)$"),
    ("POST", r"^/api/v1/mobile/local-sessions/[^/]+/messages$"),
    ("*", r"^/api/v1/mobile/push$"),
    ("POST", r"^/api/v1/mobile/devices/[^/]+/revoke$"),
    ("GET", r"^/api/v1/mobile/live$"),
    ("POST", r"^/api/v1/mobile/live/fork$"),
    ("GET", r"^/api/v1/mobile/live/progress$"),
    ("GET", r"^/api/v1/secure-work/work-items$"),
    ("GET", r"^/api/v1/secure-work/work-items/[^/]+(/change-plans|/progress)?$"),
    ("GET", r"^/api/v1/workflow-runs$"),
    # Starting a run: the person's own devices only (a foreign device is refused); scope is checked first.
    ("GET", r"^/api/v1/workflow-runs/(startable|runtime-targets)$"),
    ("POST", r"^/api/v1/workflow-runs$"),
    ("GET", r"^/api/v1/workflow-runs/(?!limits$|startable$|runtime-targets$|by-session$|work-items$)[^/]+$"),
    ("POST", r"^/api/v1/workflow-runs/(?!limits$|startable$|runtime-targets$|by-session$|work-items$)[^/]+/actions$"),
    ("GET", r"^/chat/api/artifact-preview$"),
    ("GET", r"^/chat/api/artifact-image$"),
    ("*", r"^/api/v1/mobile/live/messages$"),
    ("GET", r"^/api/v1/devices$"),
    ("*", r"^/api/v1/device-jobs(/.*)?$"),
    ("GET", r"^/api/v1/attention$"),
    ("GET", r"^/api/v1/attention/(personal|signals)$"),
    ("POST", r"^/api/v1/attention/dismiss$"),
    # Routes check membership and ownership. Named handovers and declines stay on the web.
    ("GET", r"^/api/v1/session-handovers/pool$"),
    ("POST", r"^/api/v1/session-handovers/[^/]+/accept$"),
    ("POST", r"^/api/v1/session-handovers$"),
    ("GET", r"^/api/v1/workspaces/[^/]+/agent-gateway/device-runs(/models)?$"),
    ("GET", r"^/api/v1/workspaces/[^/]+/agent-gateway/seat-mode$"),
    ("GET", r"^/chat/api/bootstrap$"),
    ("GET", r"^/chat/api/thread-groups$"),
    ("POST", r"^/chat/api/send$"),
    # Approve or reject one connector write: the route checks who may decide; "Always" stays in the web.
    ("POST", r"^/chat/api/approvals/[^/]+/(approve|reject)$"),
    ("GET", r"^/chat/api/sessions/[^/]+/(messages|view)$"),
    # A held workflow proposal: the route checks the session's owner and the catalog itself.
    ("POST", r"^/chat/api/sessions/[^/]+/workflow-proposal$"),
    ("GET", r"^/chat/api/workflows$"),
    ("GET", r"^/api/v1/work-roles/workspaces/[^/]+(/me)?$"),
    # Plugin pages: the bridge runs every call as the viewer; installing, disabling and settings stay in the web.
    ("GET", r"^/api/v1/plugins$"),
    ("GET", r"^/api/v1/plugins/[^/]+/ui$"),
    ("POST", r"^/api/v1/plugins/[^/]+/bridge$"),
    ("GET", r"^/api/v1/approvals/[^/]+$"),
    # Approvals this person may decide: the same decision checks as the web; "Always" stays in the web.
    ("POST", r"^/api/v1/approvals/[^/]+/(approve|reject)$"),
))


def phone_may_use(method: str, path: str) -> bool:
    verb = method.upper()
    return any((allowed in ("*", verb)) and pattern.match(path) for allowed, pattern in PHONE_SURFACES)


__all__ = ["PHONE_SURFACES", "phone_may_use"]
