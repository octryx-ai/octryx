"""The platform's knowledge tools, checked before Claude Code starts: it runs on without a failed MCP server."""

from __future__ import annotations

import sys
from collections.abc import Mapping
from typing import Any

import httpx

from .codex_mcp import knowledge_refusal
from .launch_settings import MCP_SERVER_NAME
from .platform import SessionContext
from .state import LocalState

UNAVAILABLE = "platform_tools_unavailable"
PHASE_KNOWLEDGE = frozenset({"knowledge_search", "knowledge_read"})


def refusal(state: LocalState, context: SessionContext, *, required: bool,
            needed: frozenset[str] = frozenset()) -> str:
    with httpx.Client() as http:
        reason = knowledge_refusal(state, context, http, needed)
    if not reason:
        return ""
    if required:
        return f"{UNAVAILABLE}: {reason}"
    sys.stderr.write(f"octryx-claude: warning: {UNAVAILABLE}: {reason} (the session starts without confirmed "
                     "Octryx knowledge tools)\n")
    sys.stderr.flush()
    return ""


def phase_knowledge(contract: Mapping[str, Any] | None) -> set[str]:
    phase = (contract or {}).get("phase")
    tools = phase.get("tools") if isinstance(phase, Mapping) else None
    if not isinstance(tools, Mapping):
        return set()
    return PHASE_KNOWLEDGE.intersection(tools.get("allow") or []).difference(tools.get("deny") or [])


def phase_refusal(state: LocalState, context: SessionContext, contract: Mapping[str, Any] | None,
                  denied_rules: list[str], *, check_connection: bool = True) -> str:
    # The run contract names the phase's tools; its shell, permission mode and prompt decide nothing here.
    needed = phase_knowledge(contract)
    if not needed:
        return ""
    server = f"mcp__{MCP_SERVER_NAME}"
    denied = set(denied_rules)
    # Claude Code hides a denied tool although the platform still lists it.
    if denied & {server, f"{server}__*"} or {f"{server}__{name}" for name in needed} & denied:
        return f"{UNAVAILABLE}_permission_denied"
    if not check_connection:
        return ""
    return refusal(state, context, required=True, needed=frozenset(needed)).replace(": ", "_")


__all__ = ["phase_knowledge", "phase_refusal", "refusal"]
