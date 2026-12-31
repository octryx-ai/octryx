"""How a governed client session is named outside the gateway: its header, its public hash and its limit state."""

from __future__ import annotations

import hashlib

AGENT_SESSION_HEADER = "x-octryx-session"
STATE_LIMIT_REACHED = "limit_reached"


def session_key_hash(session_key: str) -> str:
    return hashlib.sha256(session_key.encode("utf-8")).hexdigest()[:24]


__all__ = ["AGENT_SESSION_HEADER", "STATE_LIMIT_REACHED", "session_key_hash"]
