"""The child session tools' definitions (handlers ``tools/session_children_tool``)."""

from __future__ import annotations

from ..services.session_contracts.child_limits import (
    CANCEL_TOOL,
    CHILD_TOOL,
    MAX_PATH_PATTERNS,
    MAX_PROMPT_CHARS,
    MAX_TASKS_PER_CALL,
    MAX_TITLE_CHARS,
    STATUS_TOOL,
)


def get_session_children_definitions() -> dict[str, dict]:
    task = {"type": "object", "properties": {
        "title": {"type": "string", "description": f"What the child does, at most {MAX_TITLE_CHARS} characters."},
        "prompt": {"type": "string", "description": f"The child's whole task, at most {MAX_PROMPT_CHARS} characters: "
                                                    "it sees nothing of this session."},
        "budget_usd": {"type": "number", "description": "What the child's model calls may cost; without it the "
                                                        "Workspace's default budget, else its maximum, if one is set. "
                                                        "Calls on a person's own seat cost nothing here and are not "
                                                        "counted."},
        "read_only": {"type": "boolean", "description": "true: the child reads and reports, it changes nothing."},
        "paths": {"type": "array", "items": {"type": "string"}, "maxItems": MAX_PATH_PATTERNS,
                  "description": "Only these files may change: glob patterns relative to the work folder, a "
                                 "folder as folder/* (src/*, docs/api.md). Its shell then only reads and runs the "
                                 "Workspace's tests. Not with read_only."}},
        "required": ["title", "prompt"]}
    return {CHILD_TOOL: {"type": "function", "function": {
        "name": CHILD_TOOL,
        "description": (
            f"Start up to {MAX_TASKS_PER_CALL} child sessions of this session, each on a server runner of its own and "
            "working on one task in parallel. The Workspace's children.max_parallel run at once, the others wait for "
            "a free place. A person approves the start in Octryx unless they chose no confirmations for this turn. "
            "Each child writes a short report in its own session. A child session cannot start children of its "
            "own."),
        "parameters": {"type": "object", "properties": {"tasks": {"type": "array", "items": task}},
                       "required": ["tasks"]}}},
        STATUS_TOOL: {"type": "function", "function": {
            "name": STATUS_TOOL,
            "description": (
                "The child sessions this session started: each one's title, state (queued, starting, running, "
                "finished, failed, refused, cancelled, needs_configuration), reason and report. When all have ended, their "
                "reports also arrive in this session as one message."),
            "parameters": {"type": "object", "properties": {}, "required": []}}},
        CANCEL_TOOL: {"type": "function", "function": {
            "name": CANCEL_TOOL,
            "description": ("Cancel child sessions this session started (session_ids; all when empty): queued ones "
                            "never start, running ones are stopped."),
            "parameters": {"type": "object", "properties": {
                "session_ids": {"type": "array", "items": {"type": "string"}}}, "required": []}}}}


__all__ = ["get_session_children_definitions"]
