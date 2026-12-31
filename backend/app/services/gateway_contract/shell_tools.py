"""Shell tool names and command parsing shared by both agent and gateway evidence."""

import posixpath
import re
import shlex
from typing import Any

_SHELLS = frozenset({"sh", "bash", "zsh", "dash"})
# Tools that run a shell command: Claude Code's Bash and Monitor (Codex's exec arrives as Bash), the platform's
# own bash and Codex's raw shell in recorded calls. Every judge and every evidence reads the command through
# ``shell_command``, never by a tool name of its own (``tests/guards/test_shell_command_contract``).
SHELL_TOOL_NAMES = frozenset({"Bash", "Monitor", "bash", "shell"})


def runs_shell(tool_name: Any) -> bool:
    return str(tool_name or "") in SHELL_TOOL_NAMES


def shell_command(tool_name: Any, tool_input: Any) -> str | None:
    # None: the call runs no shell command. Recorded calls keep it under command or Codex's cmd, as text or argv.
    if not runs_shell(tool_name):
        return None
    given = tool_input if isinstance(tool_input, dict) else {}
    value = given.get("command") or given.get("cmd") or ""
    return shlex.join(str(part) for part in value) if isinstance(value, list) else str(value)


def unwrap(command: str) -> str:
    try:
        words = shlex.split(command)
    except ValueError:
        return command
    if len(words) == 3 and posixpath.basename(words[0]) in _SHELLS and re.fullmatch(r"-[a-z]*c[a-z]*", words[1]):
        return words[2]
    return command
