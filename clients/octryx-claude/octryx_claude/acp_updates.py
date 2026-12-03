"""A device turn's events (``device_sdk_events.map_message``, ``codex_events``) as ACP ``session/update``
notifications, the permission request the editor answers, and the editor's prompt as the turn's text."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .acp_wire import INVALID_PARAMS, RpcError

ALLOW_ONCE = "allow-once"
REJECT_ONCE = "reject-once"
PERMISSION_OPTIONS = [
    {"optionId": ALLOW_ONCE, "name": "Allow", "kind": "allow_once"},
    {"optionId": REJECT_ONCE, "name": "Reject", "kind": "reject_once"},
]
REJECTED = "Rejected in the editor."
CANCELLED = "The turn was cancelled."
MAX_TITLE_CHARS = 200

# Only how the editor draws the call; what a tool may do is decided by the platform's hooks.
_KINDS = {
    "Read": "read", "NotebookRead": "read",
    "Edit": "edit", "MultiEdit": "edit", "Write": "edit", "NotebookEdit": "edit",
    "Bash": "execute", "BashOutput": "execute", "KillShell": "execute",
    "Grep": "search", "Glob": "search", "LS": "search",
    "WebFetch": "fetch", "WebSearch": "fetch",
}


def tool_kind(tool: str) -> str:
    return _KINDS.get(tool, "other")


def _text(text: str) -> dict[str, Any]:
    return {"type": "text", "text": text}


def _title(tool: str, preview: str) -> str:
    first = preview.splitlines()[0] if preview else ""
    return (f"{tool}: {first}" if first else tool)[:MAX_TITLE_CHARS]


def agent_text(text: str) -> dict[str, Any]:
    return {"sessionUpdate": "agent_message_chunk", "content": _text(text)}


@dataclass
class TurnView:
    tool_calls: set[str] = field(default_factory=set)
    streamed: bool = False
    # Codex sends the launcher's own notices only as whole texts; Claude Code's whole texts repeat a stream, or
    # come from a subagent.
    whole_texts: bool = False


def updates_for(event: dict[str, Any], view: TurnView) -> list[dict[str, Any]]:
    kind = event.get("kind")
    known_calls = view.tool_calls
    if kind == "text_delta":
        view.streamed = True
        return [agent_text(str(event["text"]))]
    if kind == "text":
        streamed, view.streamed = view.streamed, False
        return [agent_text(f"{event['text']}\n")] if view.whole_texts and not streamed else []
    if kind == "error":
        return [agent_text(f"Error: {event.get('message') or 'unknown'}\n")]
    if kind == "tool_use":
        call_id, tool, preview = str(event["tool_use_id"]), str(event["tool"]), str(event.get("input_preview") or "")
        content = [{"type": "content", "content": _text(f"```diff\n{event['diff']}\n```")}] if event.get("diff") else []
        if call_id in known_calls:  # the permission request drew it already
            return [{"sessionUpdate": "tool_call_update", "toolCallId": call_id, "title": _title(tool, preview),
                     "content": content}]
        known_calls.add(call_id)
        return [{"sessionUpdate": "tool_call", "toolCallId": call_id, "title": _title(tool, preview),
                 "kind": tool_kind(tool), "status": "pending", "content": content}]
    if kind == "tool_result":
        output = str(event.get("output") or "")
        return [{"sessionUpdate": "tool_call_update", "toolCallId": str(event["tool_use_id"]),
                 "status": "failed" if event.get("is_error") else "completed",
                 "content": [{"type": "content", "content": _text(output)}] if output else []}]
    return []


def permission_request(session_id: str, tool: str, tool_input: dict[str, Any], tool_use_id: str,
                       preview: str) -> dict[str, Any]:
    return {"sessionId": session_id,
            "toolCall": {"toolCallId": tool_use_id, "title": _title(tool, preview), "kind": tool_kind(tool),
                         "status": "pending", "rawInput": tool_input},
            "options": PERMISSION_OPTIONS}


def verdict(answer: dict[str, Any]) -> tuple[str, str]:
    outcome = answer.get("outcome") if isinstance(answer.get("outcome"), dict) else {}
    if outcome.get("outcome") == "selected" and outcome.get("optionId") == ALLOW_ONCE:
        return "allow", ""
    if outcome.get("outcome") == "cancelled":
        return "deny", CANCELLED
    return "deny", REJECTED


def prompt_text(blocks: Any) -> str:
    if not isinstance(blocks, list) or not blocks:
        raise RpcError(INVALID_PARAMS, "prompt must be a non-empty list of content blocks")
    parts: list[str] = []
    for block in blocks:
        kind = block.get("type") if isinstance(block, dict) else None
        if kind == "text" and isinstance(block.get("text"), str):
            parts.append(block["text"])
        elif kind == "resource_link" and isinstance(block.get("uri"), str):
            name = str(block.get("name") or "")
            parts.append(f"{name} ({block['uri']})" if name else block["uri"])
        elif kind == "resource" and isinstance(block.get("resource"), dict) \
                and isinstance(block["resource"].get("text"), str):
            resource = block["resource"]
            parts.append(f"<context uri=\"{resource.get('uri', '')}\">\n{resource['text']}\n</context>")
        else:
            raise RpcError(INVALID_PARAMS, f"content block not supported: {kind or 'unknown'}")
    return "\n\n".join(parts)


def mcp_notice(names: list[str]) -> str:
    return ("Octryx: MCP servers configured in the editor are not connected; only servers the Workspace admits run "
            f"in governed sessions. Not connected: {', '.join(names)}.\n\n")


__all__ = [
    "TurnView",
    "agent_text",
    "mcp_notice",
    "permission_request",
    "prompt_text",
    "tool_kind",
    "updates_for",
    "verdict",
]
