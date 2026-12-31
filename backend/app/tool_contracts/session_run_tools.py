"""How the registry's run tools reach the run dispatcher. The surface that builds the tool context passes it in."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class SessionRunTools:
    from_chat: Callable[..., Awaitable[dict[str, Any]]]
    #: ``(db, *, caller, user, workspace_id, tool_name, arguments)``: inside the session endpoint, which ran the chain.
    in_session: Callable[..., Awaitable[dict[str, Any]]]


__all__ = ["SessionRunTools"]
