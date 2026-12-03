"""Which tool calls run a shell command, and which: the launcher's judges read it only here (as the platform does)."""

from __future__ import annotations

from typing import Any

# Claude Code's Bash and Monitor; Codex's shell call reaches the hooks as Bash.
SHELL_TOOL_NAMES = frozenset({"Bash", "Monitor"})


def shell_command(tool_name: Any, tool_input: Any) -> str | None:
    if str(tool_name or "") not in SHELL_TOOL_NAMES:
        return None
    given = tool_input if isinstance(tool_input, dict) else {}
    return str(given.get("command") or "")


__all__ = ["SHELL_TOOL_NAMES", "shell_command"]
