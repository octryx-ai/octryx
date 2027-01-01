"""Stateless Knowledge discovery before launching an interactive Codex session."""

from __future__ import annotations

import httpx

from .codex_hook_guard import READ_TOOLS
from .launch_settings import KNOWLEDGE_MCP_PATH
from .platform import SessionContext
from .state import LocalState
from .tokens import MCP_AUDIENCE, TokenUnavailableError, get_access_token

DISCOVERY_SECONDS = 10.0


def knowledge_refusal(state: LocalState, context: SessionContext, http: httpx.Client,
                      needed: frozenset[str] = frozenset()) -> str:
    # The platform's stateless JSON endpoint can list tools without opening a persistent MCP session.
    try:
        token = get_access_token(state, MCP_AUDIENCE, http=http)
        headers = {**context.headers(), "Authorization": f"Bearer {token}",
                   "Accept": "application/json, text/event-stream"}
        response = http.post(context.base_url + KNOWLEDGE_MCP_PATH, headers=headers, follow_redirects=False,
                             json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"}, timeout=DISCOVERY_SECONDS)
        if response.status_code != 200:
            return f"http_{response.status_code}"
        data = response.json()
    except TokenUnavailableError:
        return "authentication_required"
    except httpx.TimeoutException:
        return "timeout"
    except (ValueError, httpx.HTTPError):
        return "discovery_failed"
    if not isinstance(data, dict) or data.get("error") or data.get("id") != 1 or data.get("jsonrpc") != "2.0":
        return "invalid_response"
    result = data.get("result")
    tools = result.get("tools") if isinstance(result, dict) else None
    if not isinstance(tools, list):
        return "invalid_response"
    names = {t["name"] for t in tools if isinstance(t, dict) and isinstance(t.get("name"), str)}
    if names.intersection(READ_TOOLS) or {"tool_search", "tool_call"} <= names:
        # A generic discovery endpoint is not proof that a phase can call its named tools.
        return "" if needed <= names else "missing_phase_tools"
    return "no_read_tools"
